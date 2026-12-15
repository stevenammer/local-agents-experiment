#!/usr/bin/env python3
"""Tests for batch_summary.py, on fake receipts only.

Run with: python3 -m unittest test_batch_summary -v
"""

import json
import os
import tempfile
import unittest

import batch_summary

FULL = {
    "lane": "kaggle",
    "build_mode": "prebuilt",
    "build_minutes": 4.26,
    "minutes": 30,
    "passed": 3,
    "tasks": [
        {"task_id": "t1", "minutes": 5.0, "passed": True},
        {"task_id": "t2", "minutes": 7.0, "passed": True},
        {"task_id": "t3", "minutes": 6.0, "passed": True},
        {"task_id": "t4", "minutes": 6.0, "passed": False},
    ],
}


class SummarizeTest(unittest.TestCase):
    def test_full_receipt(self):
        row = batch_summary.summarize(FULL, "fallback")
        self.assertEqual(row["lane"], "kaggle")
        self.assertEqual(row["build_mode"], "prebuilt")
        self.assertAlmostEqual(row["build_minutes"], 4.26)
        self.assertEqual(row["tasks_run"], 4)
        self.assertEqual(row["vault_passes"], 3)
        # Mean comes from the per-task minutes, not the total.
        self.assertAlmostEqual(row["mean_minutes_per_task"], 6.0)

    def test_aliases_and_fallbacks(self):
        receipt = {"arm": "colab", "build_mode": "source",
                   "minutes": 20, "steps": 4, "vault_passes": 2}
        row = batch_summary.summarize(receipt, "fallback")
        self.assertEqual(row["lane"], "colab")
        self.assertEqual(row["tasks_run"], 4)
        self.assertEqual(row["vault_passes"], 2)
        self.assertAlmostEqual(row["build_minutes"], 20.0)
        self.assertAlmostEqual(row["mean_minutes_per_task"], 5.0)

    def test_missing_values_stay_missing(self):
        row = batch_summary.summarize({}, "lane-from-filename")
        self.assertEqual(row["lane"], "lane-from-filename")
        self.assertIsNone(row["build_minutes"])
        self.assertIsNone(row["tasks_run"])
        self.assertIsNone(row["mean_minutes_per_task"])
        table = batch_summary.format_table([row])
        self.assertIn("| lane-from-filename | - | - | - | - | - |", table)

    def test_passes_counted_from_rows_and_pipes_escaped(self):
        receipt = {"lane": "a|b", "tasks": [{"vault_pass": True},
                                            {"passed": False}]}
        row = batch_summary.summarize(receipt, "fallback")
        self.assertEqual(row["vault_passes"], 1)
        self.assertIn("a\\|b", batch_summary.format_table([row]))

    def test_non_object_is_an_error(self):
        with self.assertRaises(ValueError):
            batch_summary.summarize([1], "fallback")


class MainTest(unittest.TestCase):
    def test_cli_files_and_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in (("a.json", FULL), ("b.json", {"lane": "x"})):
                with open(os.path.join(tmp, name), "w",
                          encoding="utf-8") as handle:
                    json.dump(data, handle)
            with open(os.path.join(tmp, "notes.txt"), "w",
                      encoding="utf-8") as handle:
                handle.write("not a receipt")
            self.assertEqual(
                batch_summary.main([os.path.join(tmp, "a.json")]), 0)
            self.assertEqual(batch_summary.main([tmp]), 0)
            self.assertEqual(
                batch_summary.main([os.path.join(tmp, "nope.json")]), 1)


if __name__ == "__main__":
    unittest.main()
