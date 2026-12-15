#!/usr/bin/env python3
"""Tests for compare_runs.py, on fake tables only.

Run with: python3 -m unittest test_compare_runs -v
"""

import json
import os
import tempfile
import unittest

import compare_runs


class ParseTest(unittest.TestCase):
    def test_csv_with_header_and_extra_column(self):
        text = "task_id,result,minutes\nt1,pass,3\nt2,fail,4\n"
        self.assertEqual(compare_runs.parse_delimited(text, ","),
                         {"t1": True, "t2": False})

    def test_tsv_headerless(self):
        text = "t1\tpassed\nt2\tfailed\n"
        self.assertEqual(compare_runs.parse_delimited(text, "\t"),
                         {"t1": True, "t2": False})

    def test_json_list_and_mapping(self):
        rows = json.dumps([{"task_id": "t1", "passed": True},
                           {"id": "t2", "result": "fail"}])
        self.assertEqual(compare_runs.parse_json(rows),
                         {"t1": True, "t2": False})
        self.assertEqual(compare_runs.parse_json('{"t1": 1, "t2": "no"}'),
                         {"t1": True, "t2": False})

    def test_duplicate_and_unknown_values_are_errors(self):
        with self.assertRaises(ValueError):
            compare_runs.parse_delimited(
                "task_id,result\nt1,pass\nt1,fail\n", ",")
        with self.assertRaises(ValueError):
            compare_runs.parse_result("maybe")


class CompareTest(unittest.TestCase):
    def test_paired_table_and_unpaired_tasks(self):
        a = {"t1": True, "t2": True, "t3": False, "t4": False, "t5": True}
        b = {"t1": True, "t2": False, "t3": True, "t4": False, "t6": True}
        stats = compare_runs.compare(a, b)
        self.assertEqual(stats["paired"], 4)
        self.assertEqual(
            (stats["both_pass"], stats["a_only"],
             stats["b_only"], stats["both_fail"]),
            (1, 1, 1, 1))
        self.assertEqual(stats["discordant"], 2)
        self.assertEqual(stats["concordance_percent"], 50.0)
        self.assertEqual(stats["only_in_a"], ["t5"])
        self.assertEqual(stats["only_in_b"], ["t6"])

    def test_sign_test_matches_winrule_formula(self):
        # 4 discordant pairs, all one way: two-sided p is
        # 2 * (1/2)^4 = 0.125. One-sided greater is 0.0625, the
        # floor winrule_table.py documents for a 4/0 split.
        a = {f"t{i}": True for i in range(4)}
        b = {f"t{i}": False for i in range(4)}
        stats = compare_runs.compare(a, b)
        self.assertAlmostEqual(stats["p_value"], 0.125)
        self.assertAlmostEqual(
            compare_runs.sign_test(4, 0, alternative="greater")["p_value"],
            0.0625)

    def test_no_discordant_pairs_gives_p_one(self):
        stats = compare_runs.compare({"t1": True}, {"t1": True})
        self.assertEqual(stats["p_value"], 1.0)
        self.assertEqual(stats["concordance_percent"], 100.0)

    def test_no_paired_tasks(self):
        stats = compare_runs.compare({"t1": True}, {"t2": True})
        self.assertEqual(stats["paired"], 0)
        self.assertIsNone(stats["concordance_percent"])
        self.assertIn("n/a", compare_runs.format_report(stats))


class MainTest(unittest.TestCase):
    def test_cli_reads_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path_a = os.path.join(tmp, "a.csv")
            path_b = os.path.join(tmp, "b.json")
            with open(path_a, "w", encoding="utf-8") as handle:
                handle.write("task_id,result\nt1,pass\nt2,fail\n")
            with open(path_b, "w", encoding="utf-8") as handle:
                json.dump({"t1": True, "t2": True}, handle)
            self.assertEqual(compare_runs.main([path_a, path_b]), 0)
            self.assertEqual(
                compare_runs.main(["--json", path_a, path_b]), 0)
            self.assertEqual(
                compare_runs.main([path_a, os.path.join(tmp, "nope.csv")]),
                2)


if __name__ == "__main__":
    unittest.main()
