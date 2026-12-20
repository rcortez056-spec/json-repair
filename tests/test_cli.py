import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from json_repair.cli import main

EXAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")


class CliTests(unittest.TestCase):
    def run_cli(self, *argv, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if stdin is not None:
                with mock.patch("sys.stdin", io.StringIO(stdin)):
                    code = main(list(argv))
            else:
                code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_repair_file(self):
        code, out, err = self.run_cli(os.path.join(EXAMPLES, "chat_reply.txt"), "--report")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["name"], "Ana Ruiz")
        self.assertIn("code_fence", err)
        self.assertIn("repaired: 10 fixes", err)

    def test_stdin_compact(self):
        code, out, err = self.run_cli("--compact", stdin="{'a': [1,2,],}")
        self.assertEqual((code, out), (0, '{"a":[1,2]}\n'))
        self.assertIn("repaired: 3 fixes (single_quotes, trailing_comma x2)", err)

    def test_valid_input_reports_nothing_changed(self):
        code, out, err = self.run_cli("--compact", stdin='{"a": 1}')
        self.assertEqual((code, out), (0, '{"a":1}\n'))
        self.assertIn("already valid", err)

    def test_check_exit_codes(self):
        self.assertEqual(self.run_cli("--check", stdin='{"a": 1}')[0], 0)
        code, out, err = self.run_cli("--check", stdin="{'a': 1}")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("needs repair", err)
        code, out, err = self.run_cli("--check", stdin="no json here")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("error:", err)

    def test_unrepairable_exits_2_with_no_output(self):
        code, out, err = self.run_cli(stdin="hello")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no JSON object or array found", err)

    def test_json_report(self):
        code, out, _ = self.run_cli("--json", stdin="[1,]")
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual(data["text"], "[\n  1\n]")
        self.assertEqual(data["fixes"][0]["kind"], "trailing_comma")

    def test_missing_file(self):
        code, _, err = self.run_cli("/no/such/file.json")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_bad_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.json")
            with open(path, "wb") as fh:
                fh.write(b'{"a": "\xff"}')
            code, _, err = self.run_cli(path)
        self.assertEqual(code, 2)
        self.assertIn("not valid UTF-8", err)


if __name__ == "__main__":
    unittest.main()
