# JSON Repair for LLM Output

Language models often write JSON that does not parse: wrapped in a code fence, with chat words around it, a trailing comma, single quotes, `True` instead of `true`, a quote inside a string, or cut off when the reply ran out of tokens. This Actor repairs those texts and **lists every change it made with its line and column**, so nothing is repaired silently.

It is the [json-repair](https://github.com/rcortez056-spec/json-repair) library (Python, standard library only) running as an Actor. There is no model call and no network request: the same text always gives the same result.

## Input

| Field | What it is |
|---|---|
| `texts` | A list of texts to repair, one per model reply. Up to 1,000 texts per run, each up to 1,000,000 characters. |
| `indent` | `0` (default) gives compact JSON. `1` to `8` pretty-prints with that many spaces. |

## Output

One record per text, in the same order:

```json
{
  "index": 0,
  "ok": true,
  "changed": true,
  "fixCount": 6,
  "repairedText": "{\"name\":\"Ana\",\"active\":true,\"tags\":[\"a\",\"b\"]}",
  "fixes": [
    {"kind": "code_fence", "line": 1, "col": 1, "detail": "removed the markdown code fence"}
  ],
  "error": null
}
```

`ok` is `false` only when a text has no JSON in it to find; then `repairedText` is empty and `error` says where it gave up.

## What it repairs

Code fences and chat text around the JSON, single and curly quotes, unquoted keys, trailing, extra and missing commas, missing colons and values, `True` / `False` / `None` / `NaN` / `undefined`, numbers like `.5` or `007`, bare words, unescaped quotes and control characters, comments, cut-off output, mismatched brackets, duplicate keys, and byte-order marks.

## Pricing

Pay per event: one `text-repaired` event for each text that comes back with `ok: true`. A text that cannot be repaired is not charged. If you set a spending limit, the run stops when it is reached and says so in its status.

## Call it from code

```python
from apify_client import ApifyClient

client = ApifyClient("<YOUR_APIFY_TOKEN>")
run = client.actor("<YOUR_USERNAME>/llm-json-repair").call(run_input={"texts": ["{'a': [1, 2,]}"]})
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["repairedText"], item["fixCount"])
```

## Honest limits

- **A repair is a guess.** The output is always valid JSON, but it may not be the data the model meant. Check `fixes` when the data matters.
- **Cut-off output is closed, not completed.** Everything after the cut is gone; the `truncated` fixes tell you it happened.
- **Quotes inside strings are guessed** from what follows the quote. Unusual text can fool it, and damaged keys sometimes cannot be repaired at all.
- **The first `{` or `[` starts the JSON**, and only one JSON value is returned per text.
- **Input with no JSON in it is not repaired.** Plain text returns an error instead of invented data.
- **Nesting deeper than 200 levels is refused.**
- Tested on hand-written cases and generated, deliberately damaged JSON. It has not been run against a live model's output.

Source and tests: <https://github.com/rcortez056-spec/json-repair>. MIT license.
