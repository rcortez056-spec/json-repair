"""Tests for the Apify Actor wrapper. They need no Apify SDK: the logic is plain Python."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACTOR = ROOT / "apify-actor"
sys.path.insert(0, str(ACTOR))

from src.logic import MAX_TEXTS, process, read_options  # noqa: E402

FENCED = "```json\n{'name': 'Ana', active: True, tags: ['a', 'b',],}\n```"


class TestActorLogic(unittest.TestCase):
    def test_vendored_copy_matches_the_library(self):
        for name in ("__init__.py", "core.py"):
            self.assertEqual(
                (ROOT / "json_repair" / name).read_bytes(),
                (ACTOR / "src" / "json_repair" / name).read_bytes(),
                "apify-actor/src/json_repair/%s is out of date: copy it from json_repair/" % name,
            )

    def test_repairs_and_lists_fixes(self):
        rec = process(0, FENCED, None)
        self.assertTrue(rec["ok"])
        self.assertTrue(rec["changed"])
        self.assertEqual(rec["repairedText"], '{"name":"Ana","active":true,"tags":["a","b"]}')
        self.assertEqual(rec["fixCount"], len(rec["fixes"]))
        self.assertEqual(rec["fixes"][0], {"kind": "code_fence", "line": 1, "col": 1,
                                           "detail": "removed the markdown code fence"})
        self.assertIsNone(rec["error"])

    def test_valid_json_is_unchanged(self):
        rec = process(3, '{"a":1}', None)
        self.assertTrue(rec["ok"])
        self.assertFalse(rec["changed"])
        self.assertEqual(rec["fixCount"], 0)

    def test_text_with_no_json_is_not_ok(self):
        rec = process(2, "no json here", None)
        self.assertFalse(rec["ok"])
        self.assertEqual(rec["repairedText"], "")
        self.assertIn("no JSON", rec["error"])

    def test_indent(self):
        rec = process(0, "{'a': [1]}", 2)
        self.assertEqual(rec["repairedText"], '{\n  "a": [\n    1\n  ]\n}')

    def test_bad_items_become_records_not_crashes(self):
        self.assertFalse(process(5, 42, None)["ok"])
        self.assertFalse(process(6, None, None)["ok"])
        self.assertFalse(process(7, "x" * 1_000_001, None)["ok"])

    def test_records_are_json_serializable_and_keep_the_index(self):
        for i, text in enumerate([FENCED, "oops", '{"a":1}']):
            self.assertEqual(json.loads(json.dumps(process(i, text, None)))["index"], i)

    def test_read_options(self):
        self.assertEqual(read_options({"texts": ["a"]}), (["a"], None))
        self.assertEqual(read_options({"texts": ["a"], "indent": 4}), (["a"], 4))
        for bad in (None, [], {}, {"texts": []}, {"texts": "a"}, {"texts": ["a"], "indent": -1},
                    {"texts": ["a"], "indent": 9}, {"texts": ["a"], "indent": True},
                    {"texts": ["a"], "indent": "2"}, {"texts": ["a"] * (MAX_TEXTS + 1)}):
            with self.assertRaises(ValueError, msg=repr(bad)[:40]):
                read_options(bad)


class TestActorFiles(unittest.TestCase):
    def test_actor_files_are_valid_and_consistent(self):
        actor = json.loads((ACTOR / ".actor" / "actor.json").read_text())
        schema = json.loads((ACTOR / ".actor" / "input_schema.json").read_text())
        self.assertEqual(actor["actorSpecification"], 1)
        self.assertEqual(actor["input"], "./input_schema.json")
        self.assertEqual(schema["required"], ["texts"])
        self.assertEqual(schema["properties"]["texts"]["maxItems"], MAX_TEXTS)
        for name in ("Dockerfile", "README.md", "requirements.txt", "src/main.py", "src/__main__.py"):
            self.assertTrue((ACTOR / name).is_file(), name)

    def test_the_prefill_repairs_successfully(self):
        # Apify tests an Actor with its prefill: it must give a repaired result.
        schema = json.loads((ACTOR / ".actor" / "input_schema.json").read_text())
        texts, indent = read_options({"texts": schema["properties"]["texts"]["prefill"]})
        self.assertTrue(all(process(i, t, indent)["ok"] for i, t in enumerate(texts)))


if __name__ == "__main__":
    unittest.main()
