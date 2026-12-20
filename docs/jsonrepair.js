/* json-repair, JavaScript port of json_repair/core.py.
 * Same logic, same fix names, same messages. A test checks that both versions give identical output
 * and identical fix lists. Text positions are UTF-16 units, so line/column can differ from Python
 * for characters outside the Basic Multilingual Plane (emoji). */
(function (root) {
  "use strict";

  var MAX_DEPTH = 200;
  var WS = " \t\r\n";
  var ODD_WS = "\u00a0\ufeff";
  var STRUCT_END = ",}]";
  var ESCAPES = '"\\/bfnrt';

  var STRICT_NUMBER = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$/;
  var LOOSE_NUMBER = /^([+-]?)([0-9]*)(\.?)([0-9]*)((?:[eE][+-]?[0-9]+)?)$/;
  var RUN = /[^ \t\r\n\u00a0\ufeff,}\]]+/y;
  var KEY_RUN = /[^ \t\r\n\u00a0\ufeff:,}\]]+/y;
  var IDENT = /[A-Za-z_$][A-Za-z0-9_$-]*/y;
  var FENCE = /```[A-Za-z0-9_-]*[ \t]*\r?\n?/;
  var KEY_AHEAD = /"[^"\n]*"[ \t\r\n]*:/y;
  var HEX4 = /^[0-9a-fA-F]{4}$/;

  function Raw(text) { this.text = text; }
  function Fail(message, pos) { this.message = message; this.pos = pos; }

  function strip(text) { return text.replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, ""); }
  function stripOdd(text) { return text.replace(/^[ \t\r\n\u00a0\ufeff]+|[ \t\r\n\u00a0\ufeff]+$/g, ""); }
  function hasOdd(text) { return /[\u00a0\ufeff]/.test(text); }
  function short(text) { return text.length <= 30 ? text : text.slice(0, 30) + "..."; }
  function sticky(re, s, pos) { re.lastIndex = pos; return re.exec(s); }
  function inSet(c, set) { return c !== null && set.indexOf(c) >= 0; }

  function escapeChar(c) {
    var table = { "\n": "\\n", "\r": "\\r", "\t": "\\t", "\b": "\\b", "\f": "\\f" };
    if (table[c]) return table[c];
    return "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0");
  }

  function escBody(text) {
    var out = "";
    for (var k = 0; k < text.length; k++) {
      var c = text[k];
      if (c === "\\") out += "\\\\";
      else if (c === '"') out += '\\"';
      else if (c.charCodeAt(0) < 0x20) out += escapeChar(c);
      else out += c;
    }
    return out;
  }

  function lineCol(s, pos) {
    var line = 1;
    for (var k = 0; k < pos; k++) if (s[k] === "\n") line++;
    var nl = pos > 0 ? s.lastIndexOf("\n", pos - 1) : -1;
    return [line, pos - (nl + 1) + 1];
  }

  function Parser(text) {
    this.s = text;
    this.n = text.length;
    this.i = 0;
    this.fixes = [];
  }

  Parser.prototype.fix = function (kind, pos, detail) {
    var lc = lineCol(this.s, pos);
    this.fixes.push({ kind: kind, line: lc[0], col: lc[1], detail: detail });
  };

  Parser.prototype.peek = function () { return this.i < this.n ? this.s[this.i] : null; };

  Parser.prototype.skip = function () {
    var s = this.s, n = this.n;
    while (this.i < n) {
      var c = s[this.i];
      if (WS.indexOf(c) >= 0) {
        this.i++;
      } else if (ODD_WS.indexOf(c) >= 0) {
        this.fix("odd_whitespace", this.i, "removed a non-JSON space character");
        this.i++;
      } else if (c === "/" && s.startsWith("//", this.i)) {
        var start = this.i;
        var end = s.indexOf("\n", this.i);
        this.i = end < 0 ? n : end;
        this.fix("comment", start, "removed a // comment");
      } else if (c === "/" && s.startsWith("/*", this.i)) {
        var st = this.i;
        var e2 = s.indexOf("*/", this.i + 2);
        this.i = e2 < 0 ? n : e2 + 2;
        this.fix("comment", st, "removed a /* */ comment");
      } else {
        break;
      }
    }
  };

  Parser.prototype.value = function (depth) {
    if (depth > MAX_DEPTH) throw new Fail("nesting is deeper than " + MAX_DEPTH + " levels", this.i);
    this.skip();
    var c = this.peek();
    if (c === null) {
      this.fix("truncated", this.i, "the text ended where a value was expected; used null");
      return new Raw("null");
    }
    if (c === "{") return this.obj(depth);
    if (c === "[") return this.arr(depth);
    if (c === '"' || c === "'" || c === "\u201c" || c === "\u2018") return new Raw('"' + this.string() + '"');
    if (STRUCT_END.indexOf(c) >= 0) {
      this.fix("missing_value", this.i, "a value was missing; used null");
      return new Raw("null");
    }
    return this.word();
  };

  Parser.prototype.word = function () {
    var start = this.i;
    var m = sticky(RUN, this.s, this.i);
    var run = m[0];
    this.i = start + run.length;
    if (run === "true" || run === "false" || run === "null") return new Raw(run);
    if (run === "True" || run === "False" || run === "None") {
      var out0 = { True: "true", False: "false", None: "null" }[run];
      this.fix("python_literal", start, run + " -> " + out0);
      return new Raw(out0);
    }
    if (run === "NaN" || run === "Infinity" || run === "-Infinity" || run === "+Infinity" || run === "undefined") {
      this.fix("non_finite", start, run + " is not valid JSON; used null");
      return new Raw("null");
    }
    if (STRICT_NUMBER.test(run)) return new Raw(run);
    var lm = LOOSE_NUMBER.exec(run);
    if (lm && (lm[2] || lm[4])) {
      var out = (lm[1] === "-" ? "-" : "") + (lm[2].replace(/^0+/, "") || "0");
      if (lm[4]) out += "." + lm[4];
      out += lm[5];
      this.fix("number_fixed", start, short(run) + " -> " + out);
      return new Raw(out);
    }
    var body = escBody(run);
    this.fix("bare_word", start, "put quotes around " + short(run));
    return new Raw('"' + body + '"');
  };

  Parser.prototype.string = function (isKey) {
    var s = this.s, n = this.n;
    var start = this.i;
    var opener = s[this.i];
    this.i++;
    var smart = opener === "\u201c" || opener === "\u2018";
    if (opener === "'") this.fix("single_quotes", start, "single-quoted string");
    else if (smart) this.fix("smart_quotes", start, "curly-quoted string");
    var parts = [];
    for (;;) {
      if (this.i >= n) {
        this.fix("truncated", this.i, "the text ended inside a string; closed it");
        break;
      }
      var c = s[this.i];
      if (c === "\\") {
        if (this.i + 1 >= n) {
          this.fix("truncated", this.i, "the text ended inside a string; closed it");
          this.i = n;
          break;
        }
        var nxt = s[this.i + 1];
        if (ESCAPES.indexOf(nxt) >= 0) {
          parts.push("\\" + nxt);
          this.i += 2;
        } else if (nxt === "u") {
          var hex4 = s.slice(this.i + 2, this.i + 6);
          if (HEX4.test(hex4)) {
            parts.push("\\u" + hex4);
            this.i += 6;
          } else {
            this.fix("invalid_escape", this.i, "removed the backslash before u");
            parts.push("u");
            this.i += 2;
          }
        } else if (nxt === "'") {
          parts.push("'");
          this.i += 2;
        } else {
          this.fix("invalid_escape", this.i, "removed an invalid backslash");
          this.i += 1;
        }
        continue;
      }
      var closes;
      if (opener === '"') closes = c === '"';
      else if (opener === "'") closes = c === "'";
      else if (opener === "\u201c") closes = c === "\u201d" || c === '"';
      else closes = c === "\u2019" || c === "'";
      if (closes && smart) {
        this.i++;
        break;
      }
      if (closes) {
        if (isKey || this.realClose(this.i + 1)) {
          this.i++;
          break;
        }
        this.fix("unescaped_quote", this.i, "escaped a quote inside a string");
        parts.push(c === '"' ? '\\"' : c);
        this.i++;
        continue;
      }
      if (c.charCodeAt(0) < 0x20) {
        this.fix("unescaped_control_char", this.i, "escaped a raw control character");
        parts.push(escapeChar(c));
      } else if (c === '"') {
        parts.push('\\"');
      } else {
        parts.push(c);
      }
      this.i++;
    }
    return parts.join("");
  };

  Parser.prototype.realClose = function (j) {
    var s = this.s, n = this.n;
    while (j < n && WS.indexOf(s[j]) >= 0) j++;
    if (j >= n) return true;
    var nxt = s[j];
    if (",:}]{[".indexOf(nxt) >= 0) return true;
    if (nxt === "/" && (s.startsWith("//", j) || s.startsWith("/*", j))) return true;
    if (nxt === '"' && sticky(KEY_AHEAD, s, j)) return true;
    return false;
  };

  Parser.prototype.key = function () {
    var c = this.peek();
    if (c === '"' || c === "'" || c === "\u201c" || c === "\u2018") return this.string(true);
    if (c === "{" || c === "[" || c === ":") throw new Fail("expected a key but found " + c, this.i);
    var start = this.i;
    var run;
    var m = sticky(IDENT, this.s, this.i);
    if (m && (start + m[0].length >= this.n || " \t\r\n\u00a0\ufeff:,}]/".indexOf(this.s[start + m[0].length]) >= 0)) {
      run = m[0];
      this.i = start + run.length;
    } else {
      m = sticky(KEY_RUN, this.s, this.i);
      run = m[0];
      this.i = start + run.length;
    }
    this.fix("unquoted_key", start, "put quotes around the key " + short(run));
    return escBody(run);
  };

  Parser.prototype.obj = function (depth) {
    this.i++;
    var result = new Map();
    for (;;) {
      this.skip();
      var c = this.peek();
      if (c === null) {
        this.fix("truncated", this.i, "the text ended inside an object; closed it");
        break;
      }
      if (c === "}") { this.i++; break; }
      if (c === "]") {
        this.fix("mismatched_bracket", this.i, "found ] inside an object; closed the object first");
        break;
      }
      if (c === ",") {
        this.fix("extra_comma", this.i, "removed an extra comma");
        this.i++;
        continue;
      }
      var key = this.key();
      this.skip();
      c = this.peek();
      if (c === ":") {
        this.i++;
      } else if (c === null || STRUCT_END.indexOf(c) >= 0) {
        /* no colon and no value: the value step uses null */
      } else {
        this.fix("missing_colon", this.i, "added a missing colon");
      }
      var val = this.value(depth + 1);
      if (result.has(key)) {
        this.fix("duplicate_key", this.i, 'the key "' + short(key) + '" appears twice; the last value is kept');
      }
      result.set(key, val);
      this.skip();
      c = this.peek();
      if (c === ",") {
        var comma = this.i;
        this.i++;
        this.skip();
        if (this.peek() === "}") this.fix("trailing_comma", comma, "removed a trailing comma");
      } else if (c === "}") {
        this.i++;
        break;
      } else if (c === "]") {
        this.fix("mismatched_bracket", this.i, "found ] inside an object; closed the object first");
        break;
      } else if (c === null) {
        this.fix("truncated", this.i, "the text ended inside an object; closed it");
        break;
      } else {
        this.fix("missing_comma", this.i, "added a missing comma");
      }
    }
    return result;
  };

  Parser.prototype.arr = function (depth) {
    this.i++;
    var result = [];
    for (;;) {
      this.skip();
      var c = this.peek();
      if (c === null) {
        this.fix("truncated", this.i, "the text ended inside an array; closed it");
        break;
      }
      if (c === "]") { this.i++; break; }
      if (c === "}") {
        this.fix("mismatched_bracket", this.i, "found } inside an array; closed the array first");
        break;
      }
      if (c === ",") {
        this.fix("extra_comma", this.i, "removed an extra comma");
        this.i++;
        continue;
      }
      result.push(this.value(depth + 1));
      this.skip();
      c = this.peek();
      if (c === ",") {
        var comma = this.i;
        this.i++;
        this.skip();
        if (this.peek() === "]") this.fix("trailing_comma", comma, "removed a trailing comma");
      } else if (c === "]") {
        this.i++;
        break;
      } else if (c === "}") {
        this.fix("mismatched_bracket", this.i, "found } inside an array; closed the array first");
        break;
      } else if (c === null) {
        this.fix("truncated", this.i, "the text ended inside an array; closed it");
        break;
      } else {
        this.fix("missing_comma", this.i, "added a missing comma");
      }
    }
    return result;
  };

  function dump(value, indent, level) {
    level = level || 0;
    if (value instanceof Raw) return value.text;
    var pad, end, parts;
    if (value instanceof Map) {
      if (value.size === 0) return "{}";
      parts = [];
      if (indent === null) {
        value.forEach(function (v, k) { parts.push('"' + k + '":' + dump(v, null)); });
        return "{" + parts.join(",") + "}";
      }
      pad = " ".repeat(indent * (level + 1));
      end = " ".repeat(indent * level);
      value.forEach(function (v, k) { parts.push(pad + '"' + k + '": ' + dump(v, indent, level + 1)); });
      return "{\n" + parts.join(",\n") + "\n" + end + "}";
    }
    if (value.length === 0) return "[]";
    if (indent === null) return "[" + value.map(function (v) { return dump(v, null); }).join(",") + "]";
    pad = " ".repeat(indent * (level + 1));
    end = " ".repeat(indent * level);
    return "[\n" + value.map(function (v) { return pad + dump(v, indent, level + 1); }).join(",\n") + "\n" + end + "]";
  }

  function findStart(p) {
    var s = p.s;
    var fence = FENCE.exec(s);
    var k;
    if (fence) {
      var fenceEnd = fence.index + fence[0].length;
      for (k = fenceEnd; k < s.length; k++) {
        if (s[k] === "{" || s[k] === "[") {
          var before = stripOdd(s.slice(0, fence.index));
          if (before) p.fix("leading_text", 0, "dropped " + before.length + " characters before the code fence");
          p.fix("code_fence", fence.index, "removed the markdown code fence");
          return [k, true];
        }
      }
    }
    for (k = 0; k < s.length; k++) {
      if (s[k] === "{" || s[k] === "[") {
        var lead = stripOdd(s.slice(0, k));
        if (lead) p.fix("leading_text", 0, "dropped " + lead.length + " characters before the JSON");
        else if (hasOdd(s.slice(0, k))) p.fix("odd_whitespace", 0, "removed a non-JSON space character");
        return [k, true];
      }
    }
    var first = 0;
    while (first < s.length && WS.indexOf(s[first]) >= 0) first++;
    return [first, false];
  }

  function repair(text, indent) {
    if (typeof text !== "string") throw new TypeError("text must be a string");
    if (indent === undefined) indent = null;
    if (indent !== null && !(Number.isInteger(indent) && indent >= 0)) {
      throw new RangeError("indent must be a whole number, or null");
    }
    var p = new Parser(text);
    try {
      if (!strip(text)) throw new Fail("the input is empty", 0);
      var st = findStart(p);
      p.i = st[0];
      var value = p.value(0);
      if (!st[1]) {
        p.skip();
        if (p.fixes.length || strip(text.slice(p.i))) throw new Fail("no JSON object or array found", st[0]);
      }
      p.skip();
      var tail = strip(text.slice(p.i));
      if (tail && tail !== "```") {
        p.fix("trailing_text", p.i, "dropped " + tail.length + " characters after the JSON");
      }
      return { text: dump(value, indent), fixes: p.fixes, ok: true, error: null };
    } catch (exc) {
      if (!(exc instanceof Fail)) throw exc;
      var lc = lineCol(text, exc.pos);
      return { text: "", fixes: p.fixes, ok: false, error: exc.message + " at line " + lc[0] + ", column " + lc[1] };
    }
  }

  var api = { repair: repair, MAX_DEPTH: MAX_DEPTH };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.JsonRepair = api;
})(typeof window !== "undefined" ? window : globalThis);
