#!/usr/bin/env python3
"""Offline tests for overflow_budget.py. All numbers are invented
arithmetic checks, not measurements."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import overflow_budget as budget


class AnalyzeTests(unittest.TestCase):
    def test_tokens_round_up_per_observation(self):
        self.assertEqual(budget.tokens_for_chars(0, 4.0), 0)
        self.assertEqual(budget.tokens_for_chars(1, 4.0), 1)
        self.assertEqual(budget.tokens_for_chars(401, 4.0), 101)

    def test_overflow_step_and_steps_fit(self):
        # 100 tokens of overhead, then 250 tokens a step into a
        # 1000 token window: 350, 600, 850, 1100, so step 4 goes
        # over and 3 steps fit.
        result = budget.analyze([1000] * 6, 4.0, 1000,
                                prompt_overhead_tokens=100)
        self.assertEqual(result["overflow_step"], 4)
        self.assertEqual(result["steps_fit"], 3)
        self.assertEqual(result["headroom_tokens"], -100)

    def test_exactly_full_window_still_fits(self):
        result = budget.analyze([4000], 4.0, 1000)
        self.assertIsNone(result["overflow_step"])
        self.assertEqual(result["steps_fit"], 1)
        self.assertEqual(result["headroom_tokens"], 0)

    def test_no_overflow(self):
        result = budget.analyze([100, 200, 300], 4.0, 10000)
        self.assertIsNone(result["overflow_step"])
        self.assertEqual(result["steps_fit"], 3)

    def test_empty_list_never_overflows(self):
        result = budget.analyze([], 4.0, 1000,
                                prompt_overhead_tokens=10)
        self.assertIsNone(result["overflow_step"])
        self.assertEqual(result["steps_fit"], 0)
        self.assertEqual(result["headroom_tokens"], 990)

    def test_overhead_alone_over_window_is_step_zero(self):
        result = budget.analyze([100], 4.0, 1000,
                                prompt_overhead_tokens=1001)
        self.assertEqual(result["overflow_step"], 0)
        self.assertEqual(result["steps_fit"], 0)

    def test_per_step_overhead_counts(self):
        # 200 observation tokens plus 100 overhead a step: 300,
        # 600, 900, 1200 into 1000, so step 4 overflows.
        result = budget.analyze([800] * 5, 4.0, 1000,
                                per_step_overhead_tokens=100)
        self.assertEqual(result["overflow_step"], 4)

    def test_truncation_buys_steps(self):
        # Plain: 250 tokens a step, overflow at step 5 of 1000.
        # Capped at 400 chars: 100 tokens a step, all 8 fit.
        result = budget.analyze([1000] * 8, 4.0, 1000,
                                truncate_chars=400)
        self.assertEqual(result["overflow_step"], 5)
        truncated = result["truncated"]
        self.assertIsNone(truncated["overflow_step"])
        self.assertEqual(truncated["steps_fit"], 8)
        self.assertEqual(truncated["steps_bought"], 4)
        self.assertEqual(truncated["tokens_saved"], 8 * 150)

    def test_truncation_buys_nothing_when_nothing_overflows(self):
        result = budget.analyze([1000, 1000], 4.0, 10000,
                                truncate_chars=400)
        self.assertEqual(result["truncated"]["steps_bought"], 0)
        self.assertEqual(result["truncated"]["tokens_saved"], 300)

    def test_truncation_can_still_overflow(self):
        result = budget.analyze([100000] * 4, 4.0, 1000,
                                truncate_chars=4000)
        # Capped steps are 1000 tokens each; the second overflows.
        self.assertEqual(result["truncated"]["overflow_step"], 2)
        self.assertEqual(result["truncated"]["steps_bought"], 1)

    def test_no_truncate_limit_no_truncated_block(self):
        result = budget.analyze([100], 4.0, 1000)
        self.assertIsNone(result["truncated"])

    def test_bad_inputs_raise(self):
        bad_calls = [
            lambda: budget.analyze([-1], 4.0, 1000),
            lambda: budget.analyze([100.5], 4.0, 1000),
            lambda: budget.analyze([True], 4.0, 1000),
            lambda: budget.analyze([100], 0, 1000),
            lambda: budget.analyze([100], -2.0, 1000),
            lambda: budget.analyze([100], float("inf"), 1000),
            lambda: budget.analyze([100], 4.0, 0),
            lambda: budget.analyze([100], 4.0, 1000,
                                   prompt_overhead_tokens=-1),
            lambda: budget.analyze([100], 4.0, 1000,
                                   truncate_chars=-5),
        ]
        for call in bad_calls:
            with self.assertRaises(ValueError):
                call()

    def test_parse_sizes_text(self):
        self.assertEqual(budget.parse_sizes_text("100, 200\n300 400"),
                         [100, 200, 300, 400])
        self.assertEqual(budget.parse_sizes_text(""), [])
        with self.assertRaises(ValueError):
            budget.parse_sizes_text("100 lots")


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = budget.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_main_reports_overflow_and_truncation(self):
        code, out, _ = self.run_main(
            ["1000"] * 8 + ["--window-tokens", "1000",
                            "--chars-per-token", "4",
                            "--truncate-chars", "400"])
        self.assertEqual(code, 0)
        self.assertIn("overflows at step 5", out)
        self.assertIn("4 steps bought", out)

    def test_main_json(self):
        code, out, _ = self.run_main(
            ["4000", "--window-tokens", "1000", "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertIsNone(parsed["overflow_step"])
        self.assertEqual(parsed["steps_fit"], 1)

    def test_main_sizes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sizes.txt"
            path.write_text("1000, 1000\n1000\n", encoding="utf-8")
            code, out, _ = self.run_main(
                ["--sizes-file", str(path),
                 "--window-tokens", "600",
                 "--chars-per-token", "4"])
        self.assertEqual(code, 0)
        self.assertIn("overflows at step 3", out)

    def test_main_bad_input_exit_2(self):
        code, _, err = self.run_main(
            ["-5", "--window-tokens", "1000"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        code, _, err = self.run_main(
            ["--sizes-file", "/nonexistent/sizes.txt",
             "--window-tokens", "1000"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
