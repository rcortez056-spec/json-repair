# json-repair

[![CI](https://github.com/rcortez056-spec/json-repair/actions/workflows/ci.yml/badge.svg)](https://github.com/rcortez056-spec/json-repair/actions/workflows/ci.yml)

**[▶ Live demo](https://rcortez056-spec.github.io/json-repair/)**

Language models often write JSON that does not parse: wrapped in a code fence, with a trailing comma, single quotes, `True` instead of `true`, a quote inside a string, or cut off when the reply ran out of tokens. `json-repair` fixes those and **lists every change it made with its line and column**, so nothing is repaired silently.

Python 3.11+, standard library only, no model, no network. The live demo runs the same logic in your browser.

## Use it

```bash
pip install .
```

```python
from json_repair import repair, loads

result = repair("```json\n{'name': 'Ana', active: True, tags: ['a', 'b',],}\n```")
result.ok      # True
result.text    # '{"name":"Ana","active":true,"tags":["a","b"]}'
result.fixes   # [Fix(kind='code_fence', line=1, col=1, detail='removed the markdown code fence'), ...]

loads("{'a': [1, 2,], b: None}")   # {'a': [1, 2], 'b': None}  (raises ValueError if it cannot be repaired)
```

`repair(text, indent=2)` pretty-prints. A `Result` has `text`, `fixes`, `ok` and `error`; `ok` is false only when there is no JSON to find.

## Command line

```bash
json-repair reply.txt                 # repaired JSON on stdout, summary on stderr
cat reply.txt | json-repair --report  # list every fix with line and column
json-repair reply.txt --check         # print nothing; exit 0 valid, 1 needed repair, 2 cannot repair
json-repair reply.txt --compact --json
```

Real output for `examples/chat_reply.txt` (a chatty model reply):

```
$ json-repair examples/chat_reply.txt --report
{
  "name": "Ana Ruiz",
  "age": 34,
  "active": true,
  "tags": [
    "a",
    "b"
  ],
  "note": null
}
line 1, col 1  leading_text           dropped 37 characters before the code fence
line 2, col 1  code_fence             removed the markdown code fence
line 4, col 3  single_quotes          single-quoted string
line 4, col 11  single_quotes          single-quoted string
line 6, col 3  unquoted_key           put quotes around the key active
line 6, col 11  python_literal         True -> true
line 7, col 20  trailing_comma         removed a trailing comma
line 8, col 3  comment                removed a // comment
line 9, col 11  python_literal         None -> null
line 11, col 1  trailing_text          dropped 42 characters after the JSON
repaired: 10 fixes (leading_text, code_fence, single_quotes x2, unquoted_key, python_literal x2, trailing_comma, comment, trailing_text)
```

Output cut off in the middle (`examples/cut_off.txt`) and a mix of smaller problems (`examples/quotes_and_numbers.txt`):

```
$ json-repair examples/cut_off.txt --compact --report
{"order":{"id":1042,"items":[{"sku":"A-1","qty":2},{"sku":"B-7","qty":1}],"customer":{"name":"Dana","address":"12 Oak"}}}
line 1, col 134  truncated              the text ended inside a string; closed it
line 1, col 134  truncated              the text ended inside an object; closed it
line 1, col 134  truncated              the text ended inside an object; closed it
line 1, col 134  truncated              the text ended inside an object; closed it
repaired: 4 fixes (truncated x4)

$ json-repair examples/quotes_and_numbers.txt --compact
{"summary":"The user said \"cancel it\" twice","score":0.85,"retries":7,"next":[1,2,3]}
repaired: 5 fixes (unescaped_quote x2, number_fixed x2, mismatched_bracket)
```

## Apify Actor

`apify-actor/` wraps the library as an [Apify](https://apify.com) Actor: a list of texts in, one record per text out (repaired JSON plus every fix with its line and column). It carries its own copy of `json_repair/`, and a test fails if the copy drifts from the library. To deploy, run `apify push` inside `apify-actor/`.

## What it repairs

| Fix | Example |
|---|---|
| `code_fence`, `leading_text`, `trailing_text` | A reply with ` ```json ` around the data, or chat text before and after it |
| `single_quotes`, `smart_quotes` | `{'a': 'b'}`, curly quotes |
| `unquoted_key` | `{name: "Ana"}` |
| `trailing_comma`, `extra_comma`, `missing_comma` | `[1, 2,]`, `[1,,2]`, `{"a": 1 "b": 2}` |
| `missing_colon`, `missing_value` | `{"a" 1}`, `{"a":}` (becomes `null`) |
| `python_literal`, `non_finite` | `True`, `False`, `None`; `NaN`, `Infinity`, `undefined` (become `null`) |
| `number_fixed` | `.5`, `+3`, `007`, `5.` |
| `bare_word` | `{"status": pending}`, `2026-12-31` (get quotes) |
| `unescaped_quote`, `unescaped_control_char`, `invalid_escape` | `"she said "hi" to me"`, a raw newline in a string, `"c:\dir"` |
| `comment` | `// note`, `/* note */` |
| `truncated`, `mismatched_bracket` | Output that stops mid-way, `[1, 2}` |
| `duplicate_key` | `{"a": 1, "a": 2}` (the last value is kept) |
| `odd_whitespace` | A byte-order mark or non-breaking space |

Strings are never decoded: valid escapes are copied through exactly as written, and numbers are kept as text, so large numbers do not lose precision.

## Honest limits

- **A repair is a guess.** The output is always valid JSON, but it may not be the data the model meant. Use `--check` or `result.fixes` to see when a guess was made, and treat a repaired result with care where the data matters.
- **Cut-off output is closed, not completed.** Everything after the cut is gone, and a cut-off string keeps only the part that was written. The `truncated` fixes tell you it happened.
- **Quotes inside strings are guessed** from what follows the quote (a comma, colon, bracket or the end). Unusual text can fool it, and damaged keys sometimes cannot be repaired at all.
- **The first `{` or `[` starts the JSON.** If the chat text before it contains one (for example `[1]`), that is what gets picked up. Only one JSON value is returned; anything after it is dropped.
- **Input with no JSON in it is not repaired.** Plain text returns an error instead of inventing data.
- **Nesting deeper than 200 levels is refused.**
- **The JavaScript demo matches Python on text, not on every emoji position.** Line and column are counted in UTF-16 units in JavaScript and in characters in Python, so they can differ after a character outside the Basic Multilingual Plane.
- Tested on hand-written cases and generated, deliberately damaged JSON. It has not been run against a live model's output.

## How it is tested

```bash
python -W error -m unittest discover -s tests -t . -v
```

30 tests: about 40 hand-written cases with exact expected output, fuzz tests on 1,500 generated and then damaged documents (valid JSON must pass through with no fixes, and every repaired result must be valid JSON and repair to itself), CLI tests, Actor tests (the Actor's logic, its files, and the copy of the library), and a parity test that runs the Python and JavaScript versions on the same 3,000 texts in two output styles and requires identical output, fix lists and errors. CI runs on Python 3.11, 3.12 and 3.13 (the parity test needs Node, which CI checks is present).

## License

MIT. Copyright (c) 2026 Ramon Cortez.
