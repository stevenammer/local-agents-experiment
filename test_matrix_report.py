"""Tests for matrix_report.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import matrix_report as tool


def run_file(directory, name, payload):
    path = Path(directory) / name
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def report_of(runs, group_a=None, group_b=None):
    return tool.summarize(tool.build_matrix(runs), group_a, group_b)


class TestParsing(unittest.TestCase):
    def test_results_list_shape(self):
        entries = tool.parse_score_text(json.dumps({"results": [
            {"task": "alpha", "vault_rc": 0},
            {"task": "beta", "vault_rc": 1},
        ]}))
        self.assertEqual(entries,
                         [("alpha", "pass"), ("beta", "fail")])

    def test_bare_list_and_rc_spelling(self):
        entries = tool.parse_score_text(json.dumps([
            {"task": "alpha", "rc": 2}]))
        self.assertEqual(entries, [("alpha", "fail")])

    def test_mapping_shape(self):
        entries = tool.parse_score_text('{"alpha": 0, "beta": 3}')
        self.assertEqual(entries,
                         [("alpha", "pass"), ("beta", "fail")])

    def test_json_lines_shape(self):
        text = ('{"task": "alpha", "vault_rc": 0}\n'
                '{"task": "beta", "vault_rc": 1}\n')
        self.assertEqual(tool.parse_score_text(text),
                         [("alpha", "pass"), ("beta", "fail")])

    def test_csv_shape(self):
        text = "task,vault_rc\nalpha,0\nbeta,1\ngamma,\n"
        self.assertEqual(tool.parse_score_text(text),
                         [("alpha", "pass"), ("beta", "fail"),
                          ("gamma", "unknown")])

    def test_tsv_shape(self):
        text = "task\trc\nalpha\t0\n"
        self.assertEqual(tool.parse_score_text(text),
                         [("alpha", "pass")])

    def test_unknown_rc_shapes_stay_unknown(self):
        for bad in (None, "0", 0.0, True, "pass"):
            self.assertEqual(tool.classify_rc(bad), "unknown",
                             repr(bad))

    def test_missing_rc_key_is_unknown_not_fail(self):
        entries = tool.parse_score_text(json.dumps(
            [{"task": "alpha"}]))
        self.assertEqual(entries, [("alpha", "unknown")])

    def test_bad_shapes_raise_without_leaking_names(self):
        for text in ("", "  ", '{"nope": [1]}', '[{"rc": 0}]',
                     "task,other\nalpha,1\n"):
            with self.assertRaises(ValueError, msg=text):
                tool.parse_score_text(text)


class TestMatrix(unittest.TestCase):
    def test_table_rates_and_never_pass(self):
        runs = [
            [("alpha", "pass"), ("beta", "fail"),
             ("gamma", "fail")],
            [("alpha", "fail"), ("beta", "fail"),
             ("gamma", "pass")],
        ]
        report = report_of(runs)
        self.assertEqual([r["task"] for r in report["rows"]],
                         ["T1", "T2", "T3"])
        self.assertEqual(report["rows"][0]["cells"], ["P", "."])
        self.assertEqual(report["rows"][0]["pass_rate"], 0.5)
        self.assertEqual(report["never_pass"], ["T2"])
        text = tool.format_report(report)
        self.assertNotIn("alpha", text)
        self.assertIn("never pass: T2", text)

    def test_task_order_is_first_appearance(self):
        runs = [[("beta", "fail")],
                [("alpha", "pass"), ("beta", "pass")]]
        report = report_of(runs)
        self.assertEqual(report["rows"][0]["cells"], [".", "P"])
        self.assertEqual(report["rows"][1]["cells"], ["?", "P"])
        self.assertEqual(report["missing_cells"], 1)

    def test_missing_and_unknown_counted_separately(self):
        runs = [
            [("alpha", "unknown"), ("beta", "pass")],
            [("beta", "pass")],
        ]
        report = report_of(runs)
        self.assertEqual(report["unknown_rc_cells"], 1)
        self.assertEqual(report["missing_cells"], 1)
        self.assertEqual(report["rows"][0]["pass_rate"], None)
        self.assertEqual(report["no_known_result"], ["T1"])
        self.assertEqual(report["never_pass"], [])

    def test_rate_denominator_is_known_cells_only(self):
        runs = [[("alpha", "pass")], [("alpha", "unknown")],
                [("beta", "fail")]]
        report = report_of(runs)
        self.assertEqual(report["rows"][0]["passes"], 1)
        self.assertEqual(report["rows"][0]["known"], 1)
        self.assertEqual(report["rows"][0]["pass_rate"], 1.0)

    def test_duplicate_same_value_stands(self):
        runs = [[("alpha", "pass"), ("alpha", "pass")]]
        report = report_of(runs)
        self.assertEqual(report["rows"][0]["cells"], ["P"])
        self.assertEqual(report["duplicate_entries"], 1)
        self.assertEqual(report["conflicting_duplicates"], 0)

    def test_duplicate_conflict_becomes_unknown(self):
        runs = [[("alpha", "pass"), ("alpha", "fail")]]
        report = report_of(runs)
        self.assertEqual(report["rows"][0]["cells"], ["?"])
        self.assertEqual(report["conflicting_duplicates"], 1)
        self.assertEqual(report["never_pass"], [])

    def test_no_runs_and_no_tasks_raise(self):
        with self.assertRaises(ValueError):
            tool.build_matrix([])
        with self.assertRaises(ValueError):
            tool.build_matrix([[], []])


class TestJaccard(unittest.TestCase):
    def test_union_within_group(self):
        runs = [
            [("a", "pass"), ("b", "fail"), ("c", "fail")],
            [("a", "fail"), ("b", "pass"), ("c", "fail")],
            [("a", "pass"), ("b", "fail"), ("c", "pass")],
        ]
        report = report_of(runs, [0, 1], [2])
        overlap = report["overlap"]
        self.assertEqual(overlap["group_a_passing"], ["T1", "T2"])
        self.assertEqual(overlap["group_b_passing"], ["T1", "T3"])
        self.assertAlmostEqual(overlap["jaccard"], 1 / 3)

    def test_both_empty_is_undefined_not_one(self):
        runs = [[("a", "fail")], [("a", "fail")]]
        report = report_of(runs, [0], [1])
        self.assertIsNone(report["overlap"]["jaccard"])
        self.assertIn("undefined",
                      tool.format_report(report))

    def test_one_empty_is_zero(self):
        self.assertEqual(tool.jaccard(set(), {"T1"}), 0.0)

    def test_default_split_is_labeled(self):
        runs = [[("a", "pass")]] * 4
        report = report_of(runs)
        self.assertTrue(report["overlap"]["default_split"])
        self.assertEqual(report["overlap"]["group_a_runs"],
                         [1, 2])
        self.assertIn("default first-half",
                      tool.format_report(report))

    def test_single_run_has_no_overlap(self):
        report = report_of([[("a", "pass")]])
        self.assertIsNone(report["overlap"])
        self.assertIn("not computed",
                      tool.format_report(report))

    def test_overlapping_groups_flagged(self):
        runs = [[("a", "pass")], [("a", "pass")]]
        report = report_of(runs, [0, 1], [1])
        self.assertTrue(report["overlap"]["groups_overlap"])
        self.assertIn("inflated", tool.format_report(report))

    def test_group_parsing(self):
        self.assertEqual(tool.parse_group("1, 3,3", 4, "--x"),
                         [0, 2])
        for bad in ("", "0", "5", "x"):
            with self.assertRaises(ValueError, msg=bad):
                tool.parse_group(bad, 4, "--x")


class TestMain(unittest.TestCase):
    def test_main_ok_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            one = run_file(tmp, "one.json", {"results": [
                {"task": "alpha", "vault_rc": 0}]})
            two = run_file(tmp, "two.json", {"results": [
                {"task": "alpha", "vault_rc": 1}]})
            self.assertEqual(tool.main([one, two]), 0)
            self.assertEqual(
                tool.main([one, two, "--group-a", "1",
                           "--group-b", "2", "--json"]), 0)

    def test_main_bad_input_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = run_file(tmp, "bad.json", "not a score file")
            self.assertEqual(tool.main([bad]), 2)
            self.assertEqual(
                tool.main([str(Path(tmp) / "missing.json")]), 2)
            good = run_file(tmp, "good.json",
                            [{"task": "a", "vault_rc": 0}])
            self.assertEqual(tool.main([good, "--group-a", "1"]),
                             2)
            self.assertEqual(
                tool.main([good, "--group-a", "9",
                           "--group-b", "1"]), 2)


if __name__ == "__main__":
    unittest.main()
