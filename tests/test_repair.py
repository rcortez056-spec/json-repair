import json
import random
import unittest

from json_repair import loads, repair

# (name, input, expected compact output, expected fix kinds in order)
CASES = [
    ("valid object", '{"a": 1, "b": [true, null, "x"]}', '{"a":1,"b":[true,null,"x"]}', []),
    ("valid array", "[1, 2.5, -3e2]", "[1,2.5,-3e2]", []),
    ("scalar number", "42", "42", []),
    ("scalar string", '"hi"', '"hi"', []),
    ("trailing commas", '{"a": [1, 2,], "b": 2,}', '{"a":[1,2],"b":2}', ["trailing_comma", "trailing_comma"]),
    ("single quotes", "{'a': 'b'}", '{"a":"b"}', ["single_quotes", "single_quotes"]),
    ("apostrophe inside single quotes", "{'a': 'it's fine'}", '{"a":"it\'s fine"}', ["single_quotes", "single_quotes", "unescaped_quote"]),
    ("escaped apostrophe", "{'a': 'it\\'s'}", '{"a":"it\'s"}', ["single_quotes", "single_quotes"]),
    ("curly quotes", "{\u201ca\u201d: \u201cb\u201d}", '{"a":"b"}', ["smart_quotes", "smart_quotes"]),
    ("unquoted keys", "{a: 1, b_2: 2, c-d: 3}", '{"a":1,"b_2":2,"c-d":3}', ["unquoted_key"] * 3),
    ("python literals", '[True, False, None]', "[true,false,null]", ["python_literal"] * 3),
    ("non finite", "[NaN, Infinity, -Infinity, undefined]", "[null,null,null,null]", ["non_finite"] * 4),
    ("number fixes", "[.5, +3, 007, 5., -.25, 1.50]", "[0.5,3,7,5,-0.25,1.50]", ["number_fixed"] * 5),
    ("bare words", '{"a": hello, "b": 2024-01-01}', '{"a":"hello","b":"2024-01-01"}', ["bare_word", "bare_word"]),
    ("missing comma between pairs", '{"a": 1 "b": 2}', '{"a":1,"b":2}', ["missing_comma"]),
    ("missing comma between strings", '{"a": "x" "b": "y"}', '{"a":"x","b":"y"}', ["missing_comma"]),
    ("missing comma in array", '[1 2 3]', "[1,2,3]", ["missing_comma", "missing_comma"]),
    ("missing colon", '{"a" 1}', '{"a":1}', ["missing_colon"]),
    ("missing value", '{"a":, "b": }', '{"a":null,"b":null}', ["missing_value", "missing_value"]),
    ("key without value", '{"a"}', '{"a":null}', ["missing_value"]),
    ("extra commas", '[1,,2]', "[1,2]", ["extra_comma"]),
    ("unescaped inner quotes", '{"m": "she said "hi" to me", "n": 5}', '{"m":"she said \\"hi\\" to me","n":5}', ["unescaped_quote", "unescaped_quote"]),
    ("raw newline in string", '{"a": "line1\nline2"}', '{"a":"line1\\nline2"}', ["unescaped_control_char"]),
    ("raw tab in string", '{"a": "x\ty"}', '{"a":"x\\ty"}', ["unescaped_control_char"]),
    ("invalid escape", '{"a": "c:\\dir"}', '{"a":"c:dir"}', ["invalid_escape"]),
    ("bad unicode escape", '{"a": "\\u12"}', '{"a":"u12"}', ["invalid_escape"]),
    ("valid escapes kept", '{"a": "\\u00e9\\n\\"q\\""}', '{"a":"\\u00e9\\n\\"q\\""}', []),
    ("comments", '// top\n{"a": 1, /* mid */ "b": 2}', '{"a":1,"b":2}', ["leading_text", "comment"]),
    ("code fence", '```json\n{"a": 1}\n```', '{"a":1}', ["code_fence"]),
    ("chatty reply", 'Sure! Here it is:\n```json\n{"a": 1}\n```\nHope that helps.', '{"a":1}', ["leading_text", "code_fence", "trailing_text"]),
    ("prose around json", 'Result: {"a": 1} done', '{"a":1}', ["leading_text", "trailing_text"]),
    ("truncated object", '{"a": 1, "b": [1, 2', '{"a":1,"b":[1,2]}', ["truncated", "truncated"]),
    ("truncated string", '{"a": "hel', '{"a":"hel"}', ["truncated", "truncated"]),
    ("truncated after colon", '{"a":', '{"a":null}', ["truncated", "truncated"]),
    ("mismatched closer", '{"a": [1, 2}', '{"a":[1,2]}', ["mismatched_bracket"]),
    ("mismatched closer in object", '[{"a": 1]', '[{"a":1}]', ["mismatched_bracket"]),
    ("duplicate key", '{"a": 1, "a": 2}', '{"a":2}', ["duplicate_key"]),
    ("empty containers", '{"a": {}, "b": []}', '{"a":{},"b":[]}', []),
    ("odd whitespace", '{"a":\u00a01}', '{"a":1}', ["odd_whitespace"]),
    ("bom", '\ufeff{"a": 1}', '{"a":1}', ["odd_whitespace"]),
]

FAILS = [
    ("empty", "", "the input is empty"),
    ("only spaces", "   \n", "the input is empty"),
    ("plain prose", "hello there", "no JSON object or array found"),
    ("two words", "true false", "no JSON object or array found"),
    ("object as key", "{{}: 1}", "expected a key but found {"),
]


class CaseTests(unittest.TestCase):
    def test_cases(self):
        for name, text, expected, kinds in CASES:
            with self.subTest(name):
                result = repair(text)
                self.assertTrue(result.ok, result.error)
                self.assertEqual(result.text, expected)
                self.assertEqual([f.kind for f in result.fixes], kinds)
                json.loads(result.text)  # always valid JSON

    def test_failures(self):
        for name, text, message in FAILS:
            with self.subTest(name):
                result = repair(text)
                self.assertFalse(result.ok)
                self.assertEqual(result.text, "")
                self.assertIn(message, result.error)

    def test_fix_positions(self):
        result = repair('{\n  "a": 1,\n  "b": [1, 2,],\n}')
        self.assertEqual([(f.kind, f.line, f.col) for f in result.fixes],
                         [("trailing_comma", 3, 13), ("trailing_comma", 3, 15)])

    def test_indent(self):
        self.assertEqual(repair('{"a":[1,{"b":2}],"c":{}}', indent=2).text,
                         '{\n  "a": [\n    1,\n    {\n      "b": 2\n    }\n  ],\n  "c": {}\n}')
        for bad in (-1, True, 1.5, "2"):
            with self.assertRaises(ValueError):
                repair("{}", indent=bad)
        with self.assertRaises(TypeError):
            repair(b"{}")

    def test_loads(self):
        self.assertEqual(loads("{'a': [1, 2,], b: None}"), {"a": [1, 2], "b": None})
        with self.assertRaises(ValueError):
            loads("not json")

    def test_depth_limit(self):
        ok = repair("[" * 150 + "]" * 150)
        self.assertTrue(ok.ok)
        deep = repair("[" * 500)
        self.assertFalse(deep.ok)
        self.assertIn("deeper than 200", deep.error)

    def test_non_bmp_text_survives(self):
        result = repair('{"a": "caf\u00e9 \U0001f600 \u65e5\u672c"}')
        self.assertEqual(result.fixes, [])
        self.assertEqual(json.loads(result.text), {"a": "caf\u00e9 \U0001f600 \u65e5\u672c"})


# -- generated cases ----------------------------------------------------------

def make_doc(rng, depth=0):
    kind = rng.choice(["int", "float", "str", "bool", "null", "list", "dict"] if depth < 3 else ["int", "str", "bool", "null"])
    if kind == "int":
        return rng.choice([0, 1, -7, 42, 10 ** 12])
    if kind == "float":
        return rng.choice([0.5, -2.25, 1e-7, 3.0])
    if kind == "str":
        return rng.choice(["", "a", "hello world", "caf\u00e9", "\u65e5\u672c", 'q"uote', "back\\slash", "line\nbreak", "tab\t", "it's"])
    if kind == "bool":
        return rng.choice([True, False])
    if kind == "null":
        return None
    if kind == "list":
        return [make_doc(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    return {rng.choice(["a", "b", "key", "name", "x y", "k2"]) + str(i): make_doc(rng, depth + 1) for i in range(rng.randint(0, 4))}


def mutate(rng, text):
    for _ in range(rng.randint(1, 3)):
        op = rng.choice(["drop", "cut", "single", "comma", "undo_comma", "fence", "prose", "pylit", "comment", "insert", "dupe_quote"])
        if not text:
            break
        pos = rng.randrange(len(text))
        if op == "drop":
            text = text[:pos] + text[pos + 1:]
        elif op == "cut":
            text = text[:pos]
        elif op == "single":
            text = text.replace('"', "'", rng.randint(1, 3))
        elif op == "comma":
            text = text.replace("]", ",]", 1).replace("}", ",}", 1)
        elif op == "undo_comma":
            text = text.replace(",", " ", 1)
        elif op == "fence":
            text = "```json\n" + text + "\n```"
        elif op == "prose":
            text = rng.choice(["Here you go: ", "Sure!\n", "Output -> "]) + text + rng.choice(["", " Thanks.", "\nHope this helps"])
        elif op == "pylit":
            text = text.replace("true", "True").replace("null", "None").replace("false", "False")
        elif op == "comment":
            text = text[:pos] + rng.choice(["/* c */", "// c\n"]) + text[pos:]
        elif op == "insert":
            text = text[:pos] + rng.choice(list('{}[],:"\'\\\n ')) + text[pos:]
        else:
            text = text[:pos] + '"' + text[pos:]
    return text


def generated_inputs(count=1500, seed=20261220):
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        doc = make_doc(rng)
        raw = json.dumps(doc, ensure_ascii=rng.random() < 0.5, indent=rng.choice([None, 2]))
        out.append((doc, raw, mutate(rng, raw)))
    return out


class PropertyTests(unittest.TestCase):
    def test_valid_json_is_left_alone(self):
        for doc, raw, _ in generated_inputs(600):
            result = repair(raw)
            self.assertEqual(result.fixes, [], raw)
            self.assertEqual(json.loads(result.text), doc, raw)

    def test_output_is_always_valid_json_and_stable(self):
        repaired = 0
        for _, _, broken in generated_inputs():
            result = repair(broken)
            if not result.ok:
                self.assertEqual(result.text, "")
                self.assertRegex(result.error, r"^(no JSON object or array found|the input is empty|expected a key but found .) at line \d+, column \d+$")
                continue
            repaired += 1
            json.loads(result.text)
            again = repair(result.text)
            self.assertEqual(again.fixes, [], broken)
            self.assertEqual(again.text, result.text, broken)
        self.assertGreater(repaired, 600)


if __name__ == "__main__":
    unittest.main()
