"""Tests for v9_receipt_check.py. Run: python3 -m unittest."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import v9_receipt_check as tool


def v9(**overrides):
    receipt = {"f4_applied": True, "f4_base_sha": "aaa111",
               "f4_new_sha": "bbb222", "t4k_applied": False,
               "model": "model-x", "window": 32768}
    receipt.update(overrides)
    return receipt


def v5(**overrides):
    receipt = {"model": "model-x", "window": 32768}
    receipt.update(overrides)
    return receipt


class TestCheck(unittest.TestCase):
    def test_proceed(self):
        self.assertEqual(tool.check(v9(), v5()), [])

    def test_each_failure_named(self):
        cases = [
            (v9(f4_applied=False), "f4_applied is not true"),
            (v9(f4_applied="true"), "f4_applied is not true"),
            (v9(f4_applied=1), "f4_applied is not true"),
            (v9(f4_new_sha="aaa111"),
             "f4_base_sha equals f4_new_sha"),
            (v9(f4_base_sha=""), "missing"),
            (v9(t4k_applied=True), "t4k_applied is not false"),
            (v9(t4k_applied=0), "t4k_applied is not false"),
            (v9(model="model-y"), "model name differs"),
            (v9(window=16384), "window differs"),
        ]
        for receipt, phrase in cases:
            reasons = tool.check(receipt, v5())
            self.assertTrue(any(phrase in r for r in reasons),
                            (receipt, reasons))

    def test_missing_fields_reject(self):
        for key in ("f4_applied", "f4_base_sha", "f4_new_sha",
                    "t4k_applied", "model", "window"):
            receipt = v9()
            del receipt[key]
            self.assertTrue(tool.check(receipt, v5()), key)
        self.assertTrue(tool.check(v9(), {}))

    def test_all_failures_reported_together(self):
        reasons = tool.check(
            v9(f4_applied=False, t4k_applied=True,
               model="model-y", window=1), v5())
        self.assertEqual(len(reasons), 4)

    def test_aliases_and_nesting(self):
        receipt = v9()
        del receipt["model"], receipt["window"]
        receipt["model_name"] = "model-x"
        receipt["serving"] = {"context_window": 32768}
        baseline = {"model_id": "model-x",
                    "max_model_len": 32768}
        self.assertEqual(tool.check(receipt, baseline), [])

    def test_window_digit_string_matches_number(self):
        self.assertEqual(tool.check(v9(window="32768"), v5()), [])

    def test_window_bool_and_float_rejected(self):
        self.assertTrue(tool.check(v9(window=True), v5()))
        self.assertTrue(tool.check(v9(window=32768.0), v5()))

    def test_model_case_and_whitespace(self):
        self.assertEqual(tool.check(v9(model=" model-x "), v5()),
                         [])
        self.assertTrue(tool.check(v9(model="Model-X"), v5()))


class TestCli(unittest.TestCase):
    def _run_cli(self, tmp, v9_data, v5_data):
        paths = []
        for name, data in (("v9.json", v9_data),
                           ("v5.json", v5_data)):
            path = Path(tmp) / name
            path.write_text(
                data if isinstance(data, str) else json.dumps(data),
                encoding="utf-8")
            paths.append(str(path))
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(paths)
        return code, out.getvalue()

    def test_proceed_one_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, v9(), v5())
            self.assertEqual((code, text), (0, "PROCEED\n"))

    def test_reject_one_line_no_values_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, v9(model="secret-model-name",
                        f4_new_sha="aaa111"), v5())
            self.assertEqual(code, 1)
            self.assertTrue(text.startswith("REJECT: "))
            self.assertEqual(text.count("\n"), 1)
            self.assertNotIn("secret-model-name", text)
            self.assertNotIn("aaa111", text)

    def test_unreadable_and_non_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "{broken", v5())
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("REJECT: v9"))
            code, text = self._run_cli(tmp, v9(), "[1, 2]")
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("REJECT: v5"))
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["/nonexistent/a", "/nonexistent/b"])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue().count("\n"), 1)


if __name__ == "__main__":
    unittest.main()
