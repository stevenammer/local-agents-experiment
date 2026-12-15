#!/usr/bin/env python3
"""Offline tests for score_log_parser.py.

Line shapes are modeled from the brief, not captured from a real
score_patch.sh run; see the module docstring.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import score_log_parser as slp


def parse(text):
    results, warnings = slp.parse_log(text)
    return {r["task"]: r for r in results}, warnings


class VerdictTests(unittest.TestCase):
    def test_task_on_verdict_line(self):
        results, warnings = parse(
            "task-1 PASS passed=3 failed=0 vault_rc=0\n"
            "task-2 FAIL passed=1 failed=2 vault_rc=1\n")
        self.assertEqual(warnings, [])
        self.assertTrue(results["task-1"]["passed"])
        self.assertFalse(results["task-2"]["passed"])
        self.assertEqual(results["task-2"]["failed_count"], 2)
        self.assertEqual(results["task-2"]["vault_rc"], 1)

    def test_header_then_verdict(self):
        results, _ = parse(
            "TASK_ID: alpha\nrunning vault...\n"
            "PASS passed=2 failed=0 vault_rc=0\n"
            "=== beta ===\nFAIL passed=0 failed=1 vault_rc=1\n")
        self.assertTrue(results["alpha"]["passed"])
        self.assertFalse(results["beta"]["passed"])

    def test_task_kv_on_verdict_line(self):
        results, _ = parse("result task=gamma FAIL vault_rc=2\n")
        self.assertFalse(results["gamma"]["passed"])

    def test_bare_output_format_round_trips(self):
        results, warnings = parse("one PASS\ntwo FAIL\n")
        self.assertEqual(warnings, [])
        self.assertEqual(slp.format_results(
            list(results.values())), "one PASS\ntwo FAIL\n")

    def test_chatter_with_pass_word_is_not_a_verdict(self):
        results, warnings = parse(
            "TASK_ID: alpha\n"
            "test_login PASS (0.03s)\n"
            "all PASS criteria checked\n"
            "PASS passed=1 failed=0 vault_rc=0\n")
        self.assertEqual(list(results), ["alpha"])
        self.assertTrue(results["alpha"]["passed"])


class EmptyAndApplyTests(unittest.TestCase):
    def test_empty_patch_alone_is_fail(self):
        results, _ = parse("TASK_ID: alpha\nEMPTY PATCH\n")
        self.assertFalse(results["alpha"]["passed"])
        self.assertEqual(results["alpha"]["reason"], "empty_patch")

    def test_empty_patch_merges_with_following_verdict(self):
        results, warnings = parse(
            "TASK_ID: alpha\nEMPTY PATCH\n"
            "FAIL passed=0 failed=1 vault_rc=1\n")
        self.assertEqual(len(results), 1)
        self.assertEqual(results["alpha"]["reason"], "empty_patch")
        self.assertEqual(warnings, [])

    def test_empty_patch_on_verdict_line(self):
        results, _ = parse(
            "alpha FAIL EMPTY PATCH passed=0 failed=0 vault_rc=1\n")
        self.assertEqual(results["alpha"]["reason"], "empty_patch")

    def test_apply_failure_variants(self):
        for line in ("APPLY FAILED", "error: patch failed: x.py",
                     "patch does not apply", "failed to apply patch"):
            results, _ = parse(f"TASK_ID: alpha\n{line}\n")
            self.assertFalse(results["alpha"]["passed"], line)
            self.assertEqual(results["alpha"]["reason"],
                             "apply_failure", line)

    def test_apply_failure_then_verdict_one_result(self):
        results, _ = parse(
            "TASK_ID: alpha\nAPPLY FAILED\n"
            "FAIL passed=0 failed=0 vault_rc=3\n")
        self.assertEqual(len(results), 1)
        self.assertEqual(results["alpha"]["vault_rc"], 3)


class ContradictionTests(unittest.TestCase):
    def test_pass_with_failures_is_fail_with_warning(self):
        results, warnings = parse(
            "alpha PASS passed=2 failed=1 vault_rc=0\n")
        self.assertFalse(results["alpha"]["passed"])
        self.assertEqual(results["alpha"]["reason"], "contradiction")
        self.assertTrue(warnings)

    def test_pass_with_nonzero_vault_rc_is_fail(self):
        results, warnings = parse("alpha PASS vault_rc=1\n")
        self.assertFalse(results["alpha"]["passed"])
        self.assertTrue(warnings)

    def test_pass_with_empty_patch_is_fail(self):
        results, _ = parse("alpha PASS EMPTY PATCH vault_rc=0\n")
        self.assertFalse(results["alpha"]["passed"])
        self.assertEqual(results["alpha"]["reason"], "empty_patch")

    def test_fail_with_clean_counts_stays_fail(self):
        results, warnings = parse(
            "alpha FAIL passed=3 failed=0 vault_rc=0\n")
        self.assertFalse(results["alpha"]["passed"])
        self.assertTrue(warnings)


class BookkeepingTests(unittest.TestCase):
    def test_unscored_header_warns_and_omits(self):
        results, warnings = parse(
            "TASK_ID: alpha\nPASS vault_rc=0\n"
            "TASK_ID: beta\nvault still running\n")
        self.assertEqual(list(results), ["alpha"])
        self.assertTrue(any("beta" in w and "unscored" in w
                            for w in warnings))

    def test_verdict_without_task_warns_and_skips(self):
        results, warnings = parse("PASS passed=1 failed=0\n")
        self.assertEqual(results, {})
        self.assertTrue(warnings)

    def test_duplicate_same_result_keeps_first(self):
        results, warnings = parse(
            "alpha PASS vault_rc=0\nalpha PASS vault_rc=0\n")
        self.assertEqual(len(results), 1)
        self.assertTrue(warnings)

    def test_duplicate_opposite_result_is_error(self):
        with self.assertRaises(ValueError):
            slp.parse_log("alpha PASS vault_rc=0\n"
                          "alpha FAIL vault_rc=1\n")

    def test_order_is_first_appearance(self):
        results, _ = slp.parse_log(
            "b FAIL vault_rc=1\na PASS vault_rc=0\n")
        self.assertEqual([r["task"] for r in results], ["b", "a"])


class MainTests(unittest.TestCase):
    def run_main(self, text, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "scoring.log"
            log.write_text(text, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = slp.main([str(log), *extra])
            return code, out.getvalue(), err.getvalue()

    def test_stdout_is_only_task_lines(self):
        code, out, err = self.run_main(
            "TASK_ID: alpha\nPASS passed=1 failed=0 vault_rc=0\n"
            "beta FAIL EMPTY PATCH vault_rc=1\n")
        self.assertEqual(code, 0)
        self.assertEqual(out, "alpha PASS\nbeta FAIL\n")
        self.assertIn("parsed 2 tasks", err)

    def test_warnings_exit_1_and_json_mode(self):
        code, out, _ = self.run_main(
            "alpha PASS failed=1 vault_rc=0\n", extra=("--json",))
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)[0]["passed"])

    def test_no_tasks_exit_2(self):
        code, out, _ = self.run_main("nothing scored here\n")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
