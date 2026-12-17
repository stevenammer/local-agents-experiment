#!/usr/bin/env python3
"""Tests for receipt_guard.py, using made-up values only."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).with_name("receipt_guard.py")

DECLARED = {
    "prebuilt_pin": "pin-aaa111",
    "model_file": "model-q4.gguf",
    "build_mode": "release",
    "server_flags": ["--host", "--port", "--ctx-size"],
}
RECEIPT = {
    "prebuilt_pin": "pin-aaa111",
    "model_file": "model-q4.gguf",
    "build_mode": "release",
    "server_log_head": "starting server --host 127.0.0.1 --port 8080 --ctx-size 4096",
    "undeclared_bulk": "x" * 5000,
}


class ReceiptGuardTests(unittest.TestCase):
    def run_guard(self, receipt, declared):
        """Run the CLI on temp files; dicts are dumped, strings written raw."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, payload in (("receipt.json", receipt), ("declared.json", declared)):
                path = Path(tmp) / name
                text = payload if isinstance(payload, str) else json.dumps(payload)
                path.write_text(text, encoding="utf-8")
                paths.append(str(path))
            return subprocess.run(
                [sys.executable, str(GUARD), *paths],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_all_match(self):
        result = self.run_guard(RECEIPT, DECLARED)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "MATCH prebuilt_pin",
                "MATCH model_file",
                "MATCH build_mode",
                "MATCH server_flags",
                "OK",
            ],
        )
        self.assertNotIn("undeclared_bulk", result.stdout)
        self.assertNotIn("starting server", result.stdout)

    def test_one_pin_differs(self):
        receipt = dict(RECEIPT, prebuilt_pin="pin-bbb222")
        result = self.run_guard(receipt, DECLARED)
        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "DIFF prebuilt_pin: declared='pin-aaa111' found='pin-bbb222'",
            result.stdout,
        )
        self.assertEqual(result.stdout.splitlines()[-1], "REFUSE")

    def test_field_missing_from_receipt(self):
        receipt = {k: v for k, v in RECEIPT.items() if k != "build_mode"}
        result = self.run_guard(receipt, DECLARED)
        self.assertEqual(result.returncode, 1)
        self.assertIn("NOT RECORDED build_mode", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "REFUSE")

    def test_flag_missing_from_log_head(self):
        receipt = dict(RECEIPT, server_log_head="starting server --host 127.0.0.1")
        result = self.run_guard(receipt, DECLARED)
        self.assertEqual(result.returncode, 1)
        self.assertIn("DIFF server_flags: missing=['--port', '--ctx-size']", result.stdout)
        self.assertNotIn("starting server", result.stdout)

    def test_receipt_not_valid_json(self):
        result = self.run_guard("{not json", DECLARED)
        self.assertEqual(result.returncode, 2)
        self.assertIn("isn't valid JSON", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_declared_not_valid_json(self):
        result = self.run_guard(RECEIPT, "[oops")
        self.assertEqual(result.returncode, 2)
        self.assertIn("declared-setup", result.stderr)

    def test_non_object_top_level(self):
        result = self.run_guard(["not", "an", "object"], DECLARED)
        self.assertEqual(result.returncode, 2)
        self.assertIn("must hold a JSON object", result.stderr)

    def test_missing_file(self):
        result = subprocess.run(
            [sys.executable, str(GUARD), "/nonexistent/receipt.json", "/nonexistent/d.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("can't read receipt file", result.stderr)

    def test_server_log_head_missing_is_not_recorded(self):
        receipt = {k: v for k, v in RECEIPT.items() if k != "server_log_head"}
        result = self.run_guard(receipt, DECLARED)
        self.assertEqual(result.returncode, 1)
        self.assertIn("NOT RECORDED server_flags", result.stdout)

    def test_required_server_flags_alias(self):
        declared = {"required_server_flags": ["--host", "--nope"]}
        result = self.run_guard(RECEIPT, declared)
        self.assertEqual(result.returncode, 1)
        self.assertIn("DIFF required_server_flags: missing=['--nope']", result.stdout)

    def test_other_list_must_be_subset(self):
        declared = {"features": ["alpha", "beta"]}
        ok = self.run_guard({"features": ["beta", "alpha", "gamma"]}, declared)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("MATCH features", ok.stdout)
        bad = self.run_guard({"features": ["alpha"]}, declared)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("DIFF features: missing=['beta']", bad.stdout)

    def test_empty_declared_exits_2(self):
        result = self.run_guard(RECEIPT, {})
        self.assertEqual(result.returncode, 2)
        self.assertIn("doesn't declare any fields", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_flag_does_not_match_longer_flag(self):
        # "--port" shouldn't count as present just because the log head
        # carries "--port-extra"; it isn't the same token.
        declared = {"server_flags": ["--port"]}
        receipt = {"server_log_head": "starting server --port-extra 8080"}
        result = self.run_guard(receipt, declared)
        self.assertEqual(result.returncode, 1)
        self.assertIn("DIFF server_flags: missing=['--port']", result.stdout)

    def test_flag_matches_equals_form(self):
        declared = {"server_flags": ["--port", "--host"]}
        receipt = {"server_log_head": "starting server --port=8080 --host=127.0.0.1"}
        result = self.run_guard(receipt, declared)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MATCH server_flags", result.stdout)

    def test_flag_matches_space_form_and_string_ends(self):
        declared = {"server_flags": ["--first", "--last"]}
        receipt = {"server_log_head": "--first 1 --middle 2 --last"}
        result = self.run_guard(receipt, declared)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MATCH server_flags", result.stdout)

    def test_strict_types_are_not_equal(self):
        # 1, 1.0 and true mustn't compare equal in any pairing, even
        # though Python's == equates them.
        pairs = [(1, True), (True, 1), (1, 1.0), (1.0, 1), (True, 1.0), (0, False)]
        for declared_value, found_value in pairs:
            with self.subTest(declared=declared_value, found=found_value):
                result = self.run_guard(
                    {"count": found_value}, {"count": declared_value}
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("DIFF count:", result.stdout)

    def test_same_types_still_match(self):
        for value in (1, 1.0, True, 0, False, "one"):
            with self.subTest(value=value):
                result = self.run_guard({"count": value}, {"count": value})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("MATCH count", result.stdout)

    def test_strict_types_inside_declared_list(self):
        result = self.run_guard({"levels": [True, 2.0]}, {"levels": [1, 2]})
        self.assertEqual(result.returncode, 1)
        self.assertIn("DIFF levels: missing=[1, 2]", result.stdout)

    def test_long_values_are_truncated(self):
        declared = {"model_file": "m" * 500}
        result = self.run_guard({"model_file": "n" * 500}, declared)
        self.assertEqual(result.returncode, 1)
        diff_line = result.stdout.splitlines()[0]
        self.assertLess(len(diff_line), 220)
        self.assertIn("...", diff_line)


if __name__ == "__main__":
    unittest.main()
