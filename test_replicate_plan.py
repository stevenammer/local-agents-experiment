#!/usr/bin/env python3
"""Tests for replicate_plan.py.

Run with: python3 -m unittest test_replicate_plan -v
"""

import contextlib
import io
import unittest

import replicate_plan


class VendoredHelpersTest(unittest.TestCase):
    """The vendored helpers must keep power_table.py's definitions."""

    def test_sign_p_value_floor(self):
        self.assertEqual(replicate_plan.sign_p_value(0), 1.0)
        self.assertEqual(replicate_plan.sign_p_value(4), 0.125)
        self.assertEqual(
            replicate_plan.sign_p_value(4, "greater"), 0.0625)
        with self.assertRaises(ValueError):
            replicate_plan.sign_p_value(4, "less")

    def test_smallest_detectable_matches_original(self):
        result = replicate_plan.smallest_detectable(14)
        self.assertEqual(result["difference"], 6)
        self.assertEqual(result["p_value"], 0.03125)
        result = replicate_plan.smallest_detectable(6)
        self.assertEqual(result["difference"], 6)
        result = replicate_plan.smallest_detectable(
            6, alternative="greater")
        self.assertEqual(result["difference"], 5)
        result = replicate_plan.smallest_detectable(4)
        self.assertIsNone(result["difference"])
        with self.assertRaises(ValueError):
            replicate_plan.smallest_detectable(14, alpha=1.5)


class ReplicateTableTest(unittest.TestCase):
    def test_default_table_shape(self):
        rows = replicate_plan.replicate_table()
        self.assertEqual([row["replicates"] for row in rows],
                         [1, 2, 3, 4, 5])
        self.assertEqual([row["runs_per_arm"] for row in rows],
                         [6, 12, 18, 24, 30])
        self.assertTrue(all(row["tasks"] == 6 for row in rows))

    def test_naive_share_shrinks_task_level_doesnt(self):
        rows = replicate_plan.replicate_table()
        # The pooled sign test always needs 6 net discordant pairs
        # at alpha 0.05 two-sided; only the denominator grows.
        self.assertEqual(
            [row["naive_detectable_two_sided"] for row in rows],
            [6, 6, 6, 6, 6])
        self.assertEqual(
            [row["naive_share_two_sided"] for row in rows],
            [1.0, 0.5, 6 / 18, 0.25, 0.2])
        # The task count never grows, so neither does this.
        self.assertEqual(
            [row["task_detectable_two_sided"] for row in rows],
            [6, 6, 6, 6, 6])
        self.assertEqual(
            [row["task_share_two_sided"] for row in rows],
            [1.0] * 5)
        self.assertEqual(
            [row["task_detectable_one_sided"] for row in rows],
            [5] * 5)
        self.assertEqual(
            [row["naive_detectable_one_sided"] for row in rows],
            [5] * 5)

    def test_what_replicates_buy(self):
        rows = replicate_plan.replicate_table()
        self.assertEqual(
            [row["per_task_granularity"] for row in rows],
            [1.0, 0.5, 1 / 3, 0.25, 0.2])
        self.assertAlmostEqual(rows[0]["max_se_per_task"], 0.5)
        self.assertAlmostEqual(rows[1]["max_se_per_task"],
                               0.3535533905932738)
        self.assertAlmostEqual(rows[3]["max_se_per_task"], 0.25)
        self.assertAlmostEqual(rows[4]["max_se_per_task"],
                               0.223606797749979)

    def test_too_few_tasks_detects_nothing(self):
        row = replicate_plan.replicate_row(5, tasks=4)
        self.assertIsNone(row["task_detectable_two_sided"])
        self.assertIsNone(row["task_share_two_sided"])
        # Pooling would still claim a detectable difference, which
        # is exactly the overclaim the report warns about.
        self.assertEqual(row["naive_detectable_two_sided"], 6)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            replicate_plan.replicate_row(0)
        with self.assertRaises(ValueError):
            replicate_plan.replicate_row(1, tasks=0)
        with self.assertRaises(ValueError):
            replicate_plan.replicate_row(True)
        with self.assertRaises(ValueError):
            replicate_plan.replicate_table(max_replicates=0)


class SameArmTest(unittest.TestCase):
    def test_exact_sign_p_value(self):
        self.assertEqual(replicate_plan.exact_sign_p_value(6, 0),
                         0.03125)
        self.assertEqual(replicate_plan.exact_sign_p_value(3, 3), 1.0)
        self.assertEqual(replicate_plan.exact_sign_p_value(5, 1),
                         0.21875)
        self.assertEqual(replicate_plan.exact_sign_p_value(0, 0), 1.0)

    def test_flips_between_batches(self):
        result = replicate_plan.same_arm_discordance(
            [True, True, False, True, False, False],
            [False, True, True, True, False, True])
        self.assertEqual(result["b"], 1)
        self.assertEqual(result["c"], 2)
        self.assertEqual(result["discordant"], 3)
        self.assertEqual(result["flip_share"], 0.5)
        self.assertEqual(result["p_value_two_sided"], 1.0)

    def test_stable_batches_have_no_flips(self):
        result = replicate_plan.same_arm_discordance(
            [True, False], [True, False])
        self.assertEqual(result["discordant"], 0)
        self.assertEqual(result["p_value_two_sided"], 1.0)

    def test_mixed_outcome_tasks(self):
        result = replicate_plan.mixed_outcome_tasks(
            [0, 1, 3, 2, 3, 0], replicates=3)
        self.assertEqual(result["mixed"], 2)
        self.assertEqual(result["always_pass"], 2)
        self.assertEqual(result["always_fail"], 2)
        self.assertAlmostEqual(result["mixed_share"], 2 / 6)

    def test_same_arm_bad_inputs(self):
        with self.assertRaises(ValueError):
            replicate_plan.same_arm_discordance([True], [True, False])
        with self.assertRaises(ValueError):
            replicate_plan.same_arm_discordance([], [])
        with self.assertRaises(ValueError):
            replicate_plan.mixed_outcome_tasks([4], replicates=3)
        with self.assertRaises(ValueError):
            replicate_plan.mixed_outcome_tasks([], replicates=3)


class ReportTest(unittest.TestCase):
    def test_report_has_table_and_warnings(self):
        report = replicate_plan.format_report()
        self.assertIn("6 tasks", report)
        self.assertIn("pairing unit is the task", report)
        self.assertIn("aren't independent", report)
        self.assertIn("flaky", report)
        self.assertIn("more tasks, not more reruns", report)
        # All five replicate rows are present.
        for runs in ("6", "12", "18", "24", "30"):
            self.assertIn(runs, report)

    def test_report_flags_unreachable_alpha(self):
        report = replicate_plan.format_report(tasks=4)
        self.assertIn("can't reach alpha", report)

    def test_cli_prints_table(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = replicate_plan.main([])
        self.assertEqual(code, 0)
        self.assertIn("task-level detectable", out.getvalue())

    def test_cli_bad_alpha_returns_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = replicate_plan.main(["--alpha", "1.5"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
