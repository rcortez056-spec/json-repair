"""The browser demo runs docs/jsonrepair.js. This test runs both versions on the same inputs and
requires identical repaired text, identical fix lists and identical errors."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from json_repair import repair
from tests.test_repair import CASES, FAILS, generated_inputs

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = os.path.join(HERE, "..", "examples")


def example_texts():
    texts = []
    for name in sorted(os.listdir(EXAMPLES)):
        if name.endswith(".txt"):
            with open(os.path.join(EXAMPLES, name), encoding="utf-8") as fh:
                texts.append(fh.read())
    return texts


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class JsParityTests(unittest.TestCase):
    def run_js(self, cases):
        with tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
            with open(src, "w", encoding="utf-8") as fh:
                json.dump(cases, fh)
            subprocess.run(["node", os.path.join(HERE, "js_run.js"), src, dst], check=True, timeout=120)
            with open(dst, encoding="utf-8") as fh:
                return json.load(fh)

    def compare(self, texts):
        cases = [{"text": t, "indent": indent} for t in texts for indent in (None, 2)]
        js = self.run_js(cases)
        self.assertEqual(len(js), len(cases))
        for case, got in zip(cases, js):
            self.assertNotIn("threw", got, case["text"])
            want = repair(case["text"], case["indent"])
            expected = {
                "text": want.text,
                "fixes": [{"kind": f.kind, "line": f.line, "col": f.col, "detail": f.detail} for f in want.fixes],
                "ok": want.ok,
                "error": want.error,
            }
            self.assertEqual(got, expected, case["text"])
            if got["ok"]:
                json.loads(got["text"])

    def test_known_cases_and_examples(self):
        texts = [c[1] for c in CASES] + [c[1] for c in FAILS] + example_texts()
        self.compare(texts)

    def test_generated_cases(self):
        texts = []
        for _, raw, broken in generated_inputs():
            texts.extend([raw, broken])
        self.compare(texts)

    def test_depth_limit_matches(self):
        self.compare(["[" * 150 + "]" * 150, "[" * 500])


if __name__ == "__main__":
    unittest.main()
