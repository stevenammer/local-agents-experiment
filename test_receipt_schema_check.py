"""Tests for receipt_schema_check.py. Run: python3 -m unittest.

The key names are OPENED; the values here are made up, and
a real receipt file is NOT OPENED, so this is UNTESTED
against one.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import receipt_schema_check as tool


def v5_receipt(**overrides):
    data = {
        "steps": 12,
        "passed": 3,
        "prebuilt_tag": "tag-x",
        "prebuilt_libcuda_dirs": ["/opt/cuda/lib"],
        "prebuilt_probe": "ok",
        "build_mode": "prebuilt",
        "vram_after_load": 12345,
        "preflight_tail": "ready",
        "t4k_applied": False,
        "mini_swe_agent_version": "0.0.0",
        "input_listing": ["a.py"],
        "total_min": 4.5,
        "server_log_tail": "listening",
    }
    data.update(overrides)
    return data


def v9_receipt(**overrides):
    data = v5_receipt(f4_applied=True,
                      f4_base_sha="aaa111",
                      f4_new_sha="bbb222")
    data.update(overrides)
    return data


class TestCheck(unittest.TestCase):
    def test_key_counts(self):
        self.assertEqual(len(tool.V5_KEYS), 13)
        self.assertEqual(len(tool.V9_KEYS), 16)

    def test_exact_v5(self):
        self.assertEqual(tool.check(v5_receipt(), "v5"),
                         ([], []))

    def test_exact_v9(self):
        self.assertEqual(tool.check(v9_receipt(), "v9"),
                         ([], []))

    def test_missing_keys_sorted(self):
        data = v9_receipt()
        del data["steps"], data["f4_applied"], data["build_mode"]
        missing, unknown = tool.check(data, "v9")
        self.assertEqual(
            missing, ["build_mode", "f4_applied", "steps"])
        self.assertEqual(unknown, [])

    def test_unknown_keys_sorted(self):
        data = v9_receipt(zebra=1, apple=2)
        missing, unknown = tool.check(data, "v9")
        self.assertEqual(missing, [])
        self.assertEqual(unknown, ["apple", "zebra"])

    def test_v9_receipt_as_v5_flags_f4_keys(self):
        missing, unknown = tool.check(v9_receipt(), "v5")
        self.assertEqual(missing, [])
        self.assertEqual(
            unknown,
            ["f4_applied", "f4_base_sha", "f4_new_sha"])

    def test_v5_receipt_as_v9_misses_f4_keys(self):
        missing, unknown = tool.check(v5_receipt(), "v9")
        self.assertEqual(
            missing,
            ["f4_applied", "f4_base_sha", "f4_new_sha"])
        self.assertEqual(unknown, [])

    def test_types_are_not_checked(self):
        data = {key: None for key in tool.V9_KEYS}
        self.assertEqual(tool.check(data, "v9"), ([], []))


class TestCli(unittest.TestCase):
    def _run_cli(self, tmp, data, extra=()):
        path = Path(tmp) / "receipt.json"
        path.write_text(
            data if isinstance(data, str) else json.dumps(data),
            encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main([str(path)] + list(extra))
        return code, out.getvalue()

    def test_exact_v9_default_kind_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, v9_receipt())
            self.assertEqual(code, 0)
            self.assertEqual(
                text, "missing: none\nunknown: none\nOK\n")

    def test_exact_v5_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, v5_receipt(),
                                       ["--kind", "v5"])
            self.assertEqual(code, 0)
            self.assertTrue(text.endswith("OK\n"))

    def test_missing_is_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = v9_receipt()
            del data["total_min"]
            code, text = self._run_cli(tmp, data)
            self.assertEqual(code, 1)
            self.assertIn("missing: total_min", text)
            self.assertTrue(text.endswith("DRIFT\n"))

    def test_unknown_is_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, v9_receipt(model="model-x", window=32768))
            self.assertEqual(code, 1)
            self.assertIn("unknown: model, window", text)
            self.assertTrue(text.endswith("DRIFT\n"))

    def test_allow_extra_lists_but_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, v9_receipt(extra_key=1),
                ["--allow-extra"])
            self.assertEqual(code, 0)
            self.assertIn("unknown: extra_key", text)
            self.assertTrue(text.endswith("OK\n"))

    def test_allow_extra_still_drifts_on_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = v9_receipt(extra_key=1)
            del data["steps"]
            code, text = self._run_cli(tmp, data,
                                       ["--allow-extra"])
            self.assertEqual(code, 1)
            self.assertTrue(text.endswith("DRIFT\n"))

    def test_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "{broken")
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("ERROR: "))

    def test_non_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            for data in ("[1, 2]", '"text"', "42", "null"):
                code, text = self._run_cli(tmp, data)
                self.assertEqual(code, 2, data)
                self.assertTrue(text.startswith("ERROR: "))

    def test_unreadable(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["/nonexistent/receipt.json"])
        self.assertEqual(code, 2)
        self.assertTrue(out.getvalue().startswith("ERROR: "))


if __name__ == "__main__":
    unittest.main()
