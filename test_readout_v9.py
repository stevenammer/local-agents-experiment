"""Tests for readout_v9.py. Run: python3 -m unittest."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import readout_v9 as tool

TASKS = tool.TASKS


def run_records(passes=(), clean_empty=(), error_empty=(),
                patch=100, minutes=None, extra=None):
    records = []
    for task in TASKS:
        record = {"task": task,
                  "vault_rc": 0 if task in passes else 1,
                  "patch_bytes": patch, "exit_code": 0}
        if task in clean_empty:
            record.update(patch_bytes=0, exit_code=0,
                          vault_rc=1)
        if task in error_empty:
            record.update(patch_bytes=0, exit_code=1,
                          vault_rc=1)
        if extra:
            record.update(extra.get(task, {}))
        records.append(record)
    if minutes is None:
        return records
    return {"minutes": minutes, "results": records}


def v5():
    return tool.parse_run(json.dumps(run_records(
        passes=("T1", "T6"), clean_empty=("T3", "T5"),
        minutes=43)), "v5")


def v8():
    # Doc 37: same clean empties, plus T4 empty with exit 1.
    return tool.parse_run(json.dumps(run_records(
        passes=("T6",), clean_empty=("T3", "T5"),
        error_empty=("T4",), minutes=51)), "v8")


def v9(passes, clean_empty=(), **kwargs):
    return tool.parse_run(json.dumps(run_records(
        passes=passes, clean_empty=clean_empty, **kwargs)), "v9")


def secondary(stat="yes", last="yes", patch="yes"):
    return tool.parse_must_edit(json.dumps({"trajectories": [
        {"label": f"traj{i}", "diff_stat_before_submit": stat,
         "last_stat_non_test": last, "patch_non_test": patch}
        for i in range(1, 7)]}))


def readout(v9_run, sec=None):
    runs = {"v5": v5()[0], "v8": v8()[0], "v9": v9_run[0]}
    minutes = {"v5": 43, "v8": 51, "v9": v9_run[1]}
    return tool.readout(runs, minutes, sec or secondary())


class TestOutcomes(unittest.TestCase):
    def test_a_signal(self):
        result = readout(v9(("T1", "T2", "T6")))
        self.assertEqual(result["outcome"], "A")
        self.assertEqual(result["gained_vs_v5"], ["T2"])
        self.assertFalse(result["lost_t6"])

    def test_a_boundary_exactly_three(self):
        self.assertEqual(
            readout(v9(("T2", "T3", "T6")))["outcome"], "A")

    def test_b_empty_zero_pass_flat(self):
        result = readout(v9(("T6",)))
        self.assertEqual(result["outcome"], "B")

    def test_b_empty_one_pass_flat_with_wobble_caveat(self):
        result = readout(v9(("T1", "T6"), clean_empty=("T3",)))
        self.assertEqual(result["outcome"], "B")
        self.assertTrue(any("only to 1" in c
                            for c in result["caveats"]))

    def test_c_unchanged(self):
        result = readout(v9(("T6",), clean_empty=("T3", "T5")))
        self.assertEqual(result["outcome"], "C")

    def test_pass_up_empty_unchanged_is_not_a(self):
        result = readout(v9(("T1", "T2", "T6"),
                            clean_empty=("T3", "T5")))
        self.assertEqual(
            result["outcome"],
            "unclassified_pass_up_empty_unchanged")

    def test_pass_up_empty_down_one_is_not_a(self):
        result = readout(v9(("T1", "T2", "T6"),
                            clean_empty=("T3",)))
        self.assertEqual(
            result["outcome"],
            "unclassified_pass_up_empty_down_one")

    def test_pass_two_empty_zero_is_b_not_a(self):
        # 2/6 is level with v5, inside the band: a wobble.
        self.assertEqual(
            readout(v9(("T1", "T6")))["outcome"], "B")

    def test_empty_up(self):
        result = readout(v9(("T6",),
                            clean_empty=("T3", "T4", "T5")))
        self.assertEqual(result["outcome"],
                         "unclassified_empty_up")

    def test_pass_zero_empty_down(self):
        result = readout(v9(()))
        self.assertEqual(result["outcome"],
                         "unclassified_pass_zero")

    def test_pass_zero_empty_unchanged(self):
        result = readout(v9((), clean_empty=("T3", "T5")))
        self.assertEqual(result["outcome"],
                         "unclassified_pass_zero")

    def test_lost_t6_flagged_not_netted(self):
        result = readout(v9(("T1", "T2", "T3")))
        self.assertEqual(result["outcome"], "A")
        self.assertTrue(result["lost_t6"])
        self.assertTrue(any("T6" in c and "offsets" in c
                            for c in result["caveats"]))

    def test_t1_only_gain_over_v8_flagged(self):
        result = readout(v9(("T1", "T6")))
        self.assertTrue(any("only gain over v8 is T1" in c
                            for c in result["caveats"]))


class TestNumbers(unittest.TestCase):
    def test_baseline_numbers_and_empty_split(self):
        result = readout(v9(("T6",)))
        self.assertEqual(result["vault_pass"]["v5"]["count"], 2)
        self.assertEqual(result["vault_pass"]["v8"]["tasks"],
                         ["T6"])
        self.assertEqual(
            result["clean_submit_empty"]["v5"]["tasks"],
            ["T3", "T5"])
        # T4 in v8 is error-empty, not clean (doc 37).
        self.assertEqual(result["empty_split"]["v8"]
                         ["error_empty"], ["T4"])
        self.assertEqual(result["harms"]["v8"]["minutes"], 51)

    def test_harms_unknown_without_fields(self):
        result = readout(v9(("T6",)))
        harms = result["harms"]["v9"]
        self.assertIsNone(harms["overflow"])
        self.assertIsNone(harms["timeout"])
        self.assertIsNone(harms["rc1_no_submit"])
        self.assertIsNone(harms["minutes"])
        self.assertEqual(harms["wrong_patch"], 5)
        text = tool.format_report(result)
        self.assertIn("overflow=unknown (not in input)", text)

    def test_harms_from_optional_fields(self):
        extra = {t: {"overflow": t == "T2",
                     "timeout": t == "T3",
                     "submitted": t != "T3",
                     "exit_code": 1 if t == "T3" else 0}
                 for t in TASKS}
        result = readout(v9(("T6",), minutes=47, extra=extra))
        harms = result["harms"]["v9"]
        self.assertEqual(
            (harms["overflow"], harms["timeout"],
             harms["rc1_no_submit"], harms["minutes"]),
            (1, 1, 1, 47))

    def test_secondary_counts_and_no_treatment_caveat(self):
        result = readout(v9(("T1", "T2", "T6")),
                         sec=secondary(patch="no"))
        tally = result["secondary_must_edit_v9"]["patch_non_test"]
        self.assertEqual(tally, {"yes": 0, "no": 6, "unknown": 0})
        self.assertTrue(any("treatment was not delivered" in c
                            for c in result["caveats"]))

    def test_caveats_always_present(self):
        text = tool.format_report(readout(v9(("T6",))))
        for phrase in ("n=6 is screening", "range 1/6 to 2/6",
                       "config bundle", "not six independent",
                       "earns a repeat"):
            self.assertIn(phrase, text)


class TestNotApplicable(unittest.TestCase):
    def test_baseline_mismatch(self):
        bad_v5 = tool.parse_run(json.dumps(run_records(
            passes=("T6",), clean_empty=("T3", "T5"))), "v5")
        with self.assertRaises(tool.NotApplicable):
            tool.readout(
                {"v5": bad_v5[0], "v8": v8()[0],
                 "v9": v9(("T6",))[0]},
                {"v5": None, "v8": None, "v9": None}, secondary())

    def test_missing_task(self):
        records = run_records(passes=("T6",))[:5]
        with self.assertRaises(tool.NotApplicable):
            tool.parse_run(json.dumps(records), "v9")

    def test_real_task_id_rejected_not_echoed(self):
        records = run_records(passes=("T6",))
        records[0]["task"] = "some-real-task-id"
        with self.assertRaises(tool.NotApplicable) as caught:
            tool.parse_run(json.dumps(records), "v9")
        self.assertNotIn("some-real-task-id", str(caught.exception))

    def test_duplicate_task(self):
        records = run_records(passes=("T6",))
        records[1]["task"] = "T1"
        with self.assertRaises(tool.NotApplicable):
            tool.parse_run(json.dumps(records), "v9")

    def test_bool_and_float_fields_rejected(self):
        for field, value in (("vault_rc", True),
                             ("patch_bytes", 1.5),
                             ("patch_bytes", -1),
                             ("exit_code", "0")):
            records = run_records(passes=("T6",))
            records[0][field] = value
            with self.assertRaises(tool.NotApplicable):
                tool.parse_run(json.dumps(records), "v9")

    def test_missing_exit_code(self):
        records = run_records(passes=("T6",))
        del records[0]["exit_code"]
        with self.assertRaises(tool.NotApplicable):
            tool.parse_run(json.dumps(records), "v9")

    def test_null_exit_code_is_no_submit_empty(self):
        records = run_records(passes=("T6",),
                              clean_empty=("T3",))
        records[4].update(patch_bytes=0, exit_code=None)  # T5
        run = tool.parse_run(json.dumps(records), "v9")
        result = readout(run)
        self.assertEqual(result["empty_split"]["v9"]
                         ["no_submit_empty"], ["T5"])
        self.assertEqual(result["outcome"], "B")

    def test_must_edit_wrong_count_and_bad_value(self):
        with self.assertRaises(tool.NotApplicable):
            tool.parse_must_edit(json.dumps(
                {"trajectories": []}))
        bad = {"trajectories": [
            {"diff_stat_before_submit": "maybe",
             "last_stat_non_test": "yes",
             "patch_non_test": "yes"}] * 6}
        with self.assertRaises(tool.NotApplicable):
            tool.parse_must_edit(json.dumps(bad))

    def test_must_edit_labeled_records_sorted(self):
        records = [{"task": t, "diff_stat_before_submit": "yes",
                    "last_stat_non_test": "no",
                    "patch_non_test": "unknown"}
                   for t in reversed(TASKS)]
        counts = tool.parse_must_edit(json.dumps(records))
        self.assertEqual(counts["patch_non_test"]["unknown"], 6)


class TestCli(unittest.TestCase):
    def _write(self, directory, name, data):
        path = Path(directory) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_cli_outcome_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [
                self._write(tmp, "v5.json", run_records(
                    passes=("T1", "T6"),
                    clean_empty=("T3", "T5"), minutes=43)),
                self._write(tmp, "v8.json", run_records(
                    passes=("T6",), clean_empty=("T3", "T5"),
                    error_empty=("T4",), minutes=51)),
                self._write(tmp, "v9.json", run_records(
                    passes=("T1", "T2", "T6"))),
                self._write(tmp, "me.json", {"trajectories": [
                    {"diff_stat_before_submit": "yes",
                     "last_stat_non_test": "yes",
                     "patch_non_test": "yes"}] * 6}),
            ]
            out = io.StringIO()
            with redirect_stdout(out):
                code = tool.main(paths)
            self.assertEqual(code, 0)
            self.assertIn("outcome: A", out.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                code = tool.main(paths + ["--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())
                             ["outcome"], "A")
            out = io.StringIO()
            with redirect_stdout(out):
                code = tool.main([paths[0]] * 3 + [paths[3]])
            self.assertEqual(code, 2)
            self.assertIn("plan not applicable", out.getvalue())

    def test_cli_unreadable(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["/nonexistent/a", "/nonexistent/b",
                              "/nonexistent/c", "/nonexistent/d"])
        self.assertEqual(code, 2)
        self.assertIn("plan not applicable", out.getvalue())


if __name__ == "__main__":
    unittest.main()
