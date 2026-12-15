"""Tests for empty_cause_split.py. Run: python3 -m unittest."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import empty_cause_split as tool


def rec(task=None, patch=0, exit_code=0, submitted=None):
    record = {"patch_bytes": patch, "exit_code": exit_code}
    if task is not None:
        record["task"] = task
    if submitted is not None:
        record["submitted"] = submitted
    return record


class TestClasses(unittest.TestCase):
    def test_three_way_split(self):
        result = tool.split([
            rec("T3", 0, 0),            # clean
            rec("T5", 0, 0, True),      # clean
            rec("T4", 0, 1, True),      # error
            rec("T2", 0, 1),            # error, no submitted field
            rec("T1", 0, None),         # no submit recorded
            rec("T6", 500, 0),          # not empty
        ])
        self.assertEqual(result["counts"], {
            "clean_submit_empty": 2, "error_empty": 2,
            "timeout_empty": 1, "unknown_empty": 0,
            "not_empty": 1})
        self.assertEqual(result["labels"]["clean_submit_empty"],
                         ["T3", "T5"])
        self.assertEqual(result["labels"]["timeout_empty"], ["T1"])

    def test_no_submit_beats_nonzero_exit_and_flags(self):
        result = tool.split([rec("T1", 0, 124, False)])
        self.assertEqual(result["counts"]["timeout_empty"], 1)
        self.assertEqual(result["flags"],
                         {"no_submit_and_nonzero_exit": 1})

    def test_no_submit_null_exit_no_flag(self):
        result = tool.split([rec("T1", 0, None, False)])
        self.assertEqual(result["counts"]["timeout_empty"], 1)
        self.assertEqual(result["flags"], {})

    def test_exit_zero_but_no_submit_is_unknown(self):
        result = tool.split([rec("T1", 0, 0, False)])
        self.assertEqual(result["counts"]["unknown_empty"], 1)
        self.assertEqual(result["counts"]["clean_submit_empty"], 0)

    def test_missing_patch_bytes_is_unknown_not_empty(self):
        result = tool.split([{"exit_code": 0, "task": "T1"}])
        self.assertEqual(result["counts"]["unknown_empty"], 1)
        self.assertEqual(result["flags"],
                         {"patch_bytes_missing": 1})

    def test_nonempty_never_in_split(self):
        result = tool.split([rec("T1", 1, 1, False)])
        self.assertEqual(result["counts"]["not_empty"], 1)
        self.assertEqual(result["empty_or_unknown_total"], 0)

    def test_real_task_id_sanitized(self):
        result = tool.split([rec("some-real-task-id", 0, 0),
                             rec(None, 0, 1)])
        text = tool.format_report(result)
        self.assertNotIn("some-real-task-id", text)
        self.assertIn("record1", text)
        self.assertIn("record2", text)

    def test_caveats_present(self):
        text = tool.format_report(tool.split([rec("T1")]))
        self.assertIn("proxy", text)
        self.assertIn("screening", text)


class TestParsing(unittest.TestCase):
    def test_json_forms(self):
        records = [rec("T1"), rec("T2", 0, 1)]
        for text in (json.dumps(records),
                     json.dumps({"records": records}),
                     "\n".join(json.dumps(r) for r in records)):
            result = tool.split(tool.parse_records(text))
            self.assertEqual(result["total_records"], 2)

    def test_csv(self):
        text = ("task,patch_bytes,exit_code,submitted\n"
                "T3,0,0,true\n"
                "T4,0,1,\n"
                "T1,0,,false\n"
                "T6,900,0,true\n")
        result = tool.split(tool.parse_records(text))
        self.assertEqual(result["counts"]["clean_submit_empty"], 1)
        self.assertEqual(result["counts"]["error_empty"], 1)
        self.assertEqual(result["counts"]["timeout_empty"], 1)
        self.assertEqual(result["counts"]["not_empty"], 1)

    def test_bad_types_rejected(self):
        for bad in ({"patch_bytes": True},
                    {"patch_bytes": 1.5},
                    {"patch_bytes": -3},
                    {"patch_bytes": "0"},
                    {"patch_bytes": 0, "exit_code": "0"},
                    {"patch_bytes": 0, "submitted": "yes"}):
            with self.assertRaises(tool.BadInput):
                tool.split([bad])

    def test_empty_and_garbage_rejected(self):
        for text in ("", "   ", "not json at all {{{"):
            with self.assertRaises(tool.BadInput):
                tool.split(tool.parse_records(text))
        with self.assertRaises(tool.BadInput):
            tool.split([])


class TestCli(unittest.TestCase):
    def test_cli_json_and_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records.json"
            path.write_text(json.dumps(
                [rec("T3", 0, 0), rec("T4", 0, 1)]),
                encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = tool.main([str(path), "--json"])
            self.assertEqual(code, 0)
            parsed = json.loads(out.getvalue())
            self.assertEqual(
                parsed["counts"]["clean_submit_empty"], 1)
            path.write_text("{broken", encoding="utf-8")
            with redirect_stdout(io.StringIO()), \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(tool.main([str(path)]), 2)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(
                    tool.main(["/nonexistent/x.json"]), 2)


if __name__ == "__main__":
    unittest.main()
