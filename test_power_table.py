#!/usr/bin/env python3
"""Tests for power_table.py.

Run with: python3 -m unittest test_power_table -v
"""

import unittest

import power_table


class RowTest(unittest.TestCase):
    def test_a_passes_everything_at_14(self):
        row = power_table.row_for(14, 14)
        self.assertEqual(row["k_min"], 12)
        self.assertEqual(row["one_way_losses"], 2)
        # K cannot win a task A failed, so c is 0 and the margin
        # caps b at 2. No churn can hide here.
        self.assertEqual(row["max_discordant"], 2)
        self.assertEqual((row["max_split_b"], row["max_split_c"]),
                         (2, 0))
        self.assertEqual(row["k_at_max_discordant"], 12)

    def test_churn_hides_behind_margin_at_14(self):
        row = power_table.row_for(14, 12)
        self.assertEqual(row["k_min"], 10)
        self.assertEqual(row["one_way_losses"], 2)
        # b=4, c=2 also leaves k=10, with 6 discordant pairs.
        self.assertEqual(row["max_discordant"], 6)
        self.assertEqual((row["max_split_b"], row["max_split_c"]),
                         (4, 2))
        self.assertEqual(row["k_at_max_discordant"], 10)

    def test_midrange_a_allows_total_churn(self):
        row = power_table.row_for(14, 7)
        self.assertEqual(row["max_discordant"], 14)
        self.assertEqual((row["max_split_b"], row["max_split_c"]),
                         (7, 7))
        self.assertEqual(row["k_at_max_discordant"], 7)

    def test_low_a(self):
        row = power_table.row_for(14, 1)
        self.assertEqual(row["k_min"], 0)
        self.assertEqual(row["one_way_losses"], 1)
        row = power_table.row_for(14, 0)
        self.assertEqual(row["k_min"], 0)
        self.assertEqual(row["one_way_losses"], 0)

    def test_n6_rows(self):
        self.assertEqual(power_table.row_for(6, 6)["max_discordant"], 2)
        row = power_table.row_for(6, 3)
        self.assertEqual(row["max_discordant"], 6)
        self.assertEqual((row["max_split_b"], row["max_split_c"]),
                         (3, 3))
        self.assertEqual(len(power_table.power_table(6)), 7)
        self.assertEqual(len(power_table.power_table(14)), 15)

    def test_margin_is_a_parameter(self):
        row = power_table.row_for(14, 14, margin=0)
        self.assertEqual(row["k_min"], 14)
        self.assertEqual(row["max_discordant"], 0)
        row = power_table.row_for(14, 14, margin=4)
        self.assertEqual(row["one_way_losses"], 4)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            power_table.row_for(14, 15)
        with self.assertRaises(ValueError):
            power_table.row_for(0, 0)
        with self.assertRaises(ValueError):
            power_table.row_for(14, 10, margin=-1)
        with self.assertRaises(ValueError):
            power_table.row_for(14, True)


class DetectableTest(unittest.TestCase):
    def test_n14_two_sided(self):
        result = power_table.smallest_detectable(14)
        # 5 discordant all one way: p = 2/32 = 0.0625, not
        # enough. 6 gives 2/64 = 0.03125.
        self.assertEqual(result["difference"], 6)
        self.assertEqual(result["p_value"], 0.03125)
        self.assertAlmostEqual(result["share"], 6 / 14)

    def test_n14_one_sided(self):
        result = power_table.smallest_detectable(
            14, alternative="greater")
        self.assertEqual(result["difference"], 5)
        self.assertEqual(result["p_value"], 0.03125)

    def test_n6_needs_a_clean_sweep_two_sided(self):
        result = power_table.smallest_detectable(6)
        self.assertEqual(result["difference"], 6)
        self.assertEqual(result["p_value"], 0.03125)
        result = power_table.smallest_detectable(
            6, alternative="greater")
        self.assertEqual(result["difference"], 5)

    def test_unreachable_alpha(self):
        result = power_table.smallest_detectable(4)
        self.assertIsNone(result["difference"])
        self.assertEqual(result["p_value"], 0.125)

    def test_sign_p_value_floor(self):
        self.assertEqual(power_table.sign_p_value(0), 1.0)
        self.assertEqual(power_table.sign_p_value(4), 0.125)
        self.assertEqual(
            power_table.sign_p_value(4, "greater"), 0.0625)
        with self.assertRaises(ValueError):
            power_table.sign_p_value(4, "less")
        with self.assertRaises(ValueError):
            power_table.smallest_detectable(14, alpha=1.5)

    def test_report_mentions_both_sizes(self):
        report = power_table.format_report()
        self.assertIn("N = 14", report)
        self.assertIn("N = 6", report)
        self.assertIn("smallest detectable difference", report)


if __name__ == "__main__":
    unittest.main()
