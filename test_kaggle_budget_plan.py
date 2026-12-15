"""Tests for kaggle_budget_plan.py. Fixtures are invented, but
the quota shape matches quota_tracker.py --json output."""

import json
import tempfile
import unittest
from pathlib import Path

import kaggle_budget_plan as kbp


def quota_output(used=10.0, limit=30.0, week="2026-W51",
                 week_start="2026-12-14"):
    # Same shape quota_tracker.py prints with --json: weeks with
    # platform rows carrying used_hours, limit_hours, hours_left.
    return {
        "timezone": "UTC",
        "week_definition": "ISO week, Monday 00:00 local to "
                           "next Monday 00:00",
        "naive_timestamps_read_as": "UTC",
        "limits_configured": {"kaggle": limit}
        if limit is not None else {},
        "weeks": [{
            "week": week,
            "week_start": week_start,
            "week_end_exclusive": "2026-12-21",
            "platforms": [{
                "platform": "kaggle",
                "used_hours": used,
                "limit_hours": limit,
                "hours_left": None if limit is None
                else limit - used,
                "by_accelerator_hours": {"T4": used},
                "session_pieces": 3,
                "overlapping_pairs": 0,
                "double_counted_hours": 0.0,
            }],
            "combined": None,
        }],
        "malformed_rows": [],
    }


class ParseBatchesTests(unittest.TestCase):
    def test_named_and_bare(self):
        self.assertEqual(
            kbp.parse_batches(["v5=90", "75"]),
            [("v5", 90.0), ("batch2", 75.0)])

    def test_bad_specs_raise(self):
        for specs in ([], ["v5=soon"], ["v5=0"], ["=90"],
                      ["v5=-5"]):
            with self.assertRaises(ValueError):
                kbp.parse_batches(specs)


class PlanTests(unittest.TestCase):
    def test_all_fit(self):
        result = kbp.plan([("a", 90), ("b", 60)],
                          used_hours=10.0, limit_hours=30.0)
        self.assertTrue(result["all_fit"])
        self.assertEqual(result["remaining_minutes_before"],
                         1200.0)
        self.assertEqual(result["remaining_minutes_after"],
                         1050.0)

    def test_deferred_in_order_smaller_later_batch_fits(self):
        # 60 minutes left: big doesn't fit, small after it does.
        result = kbp.plan([("big", 90), ("small", 30)],
                          used_hours=29.0, limit_hours=30.0)
        self.assertFalse(result["all_fit"])
        self.assertEqual(result["deferred"], ["big"])
        self.assertTrue(result["entries"][1]["fits"])

    def test_already_over_limit(self):
        result = kbp.plan([("a", 10)], used_hours=31.0,
                          limit_hours=30.0)
        self.assertEqual(result["deferred"], ["a"])


class ResolveTests(unittest.TestCase):
    def test_limit_from_quota_output(self):
        used, limit, source, _, _ = kbp.resolve(quota_output())
        self.assertEqual((used, limit), (10.0, 30.0))
        self.assertIn("quota output", source)

    def test_limit_arg_wins(self):
        _, limit, source, _, _ = kbp.resolve(
            quota_output(), limit_hours=12.0)
        self.assertEqual(limit, 12.0)
        self.assertIn("--limit-hours", source)

    def test_no_limit_anywhere_is_an_error(self):
        with self.assertRaises(ValueError):
            kbp.resolve(quota_output(limit=None))

    def test_limit_from_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "quota.json"
            config.write_text(json.dumps(
                {"limits_hours": {"kaggle": 20}}),
                encoding="utf-8")
            _, limit, source, _, _ = kbp.resolve(
                quota_output(limit=None),
                config_path=str(config))
        self.assertEqual(limit, 20.0)
        self.assertIn("config file", source)

    def test_missing_platform_row_needs_used_hours(self):
        with self.assertRaises(ValueError):
            kbp.resolve(quota_output(), platform="colab")
        used, _, _, _, _ = kbp.resolve(
            quota_output(), platform="colab", used_hours=1.0,
            limit_hours=5.0)
        self.assertEqual(used, 1.0)

    def test_week_selection(self):
        quota = quota_output()
        quota["weeks"].append(
            quota_output(used=1.0, week="2026-W52",
                         week_start="2026-12-21")["weeks"][0])
        used, _, _, week_row, _ = kbp.resolve(quota)
        self.assertEqual(week_row["week"], "2026-W52")
        self.assertEqual(used, 1.0)
        used, _, _, _, _ = kbp.resolve(quota, week="2026-W51")
        self.assertEqual(used, 10.0)
        with self.assertRaises(ValueError):
            kbp.resolve(quota, week="2026-W99")


class MainTests(unittest.TestCase):
    def test_main_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quota.json"
            path.write_text(json.dumps(quota_output()),
                            encoding="utf-8")
            self.assertEqual(
                kbp.main([str(path), "--batch", "v5=90",
                          "--batch", "v6=75"]), 0)
            self.assertEqual(kbp.main([str(path)]), 2)

    def test_main_without_any_limit_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quota.json"
            path.write_text(json.dumps(quota_output(limit=None)),
                            encoding="utf-8")
            self.assertEqual(
                kbp.main([str(path), "90"]), 2)
            self.assertEqual(
                kbp.main([str(path), "90",
                          "--limit-hours", "30"]), 0)


if __name__ == "__main__":
    unittest.main()
