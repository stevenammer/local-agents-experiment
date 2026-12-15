#!/usr/bin/env python3
"""Offline tests for run_summary.py, on invented directories.

Every directory here is made up in a tempfile. The receipt and
trajectory shapes are the UNVERIFIED ones run_summary.py
documents; no real batch directory was opened for these tests.
The exit_status strings are the ones doc33 reports from real
runs.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import run_summary

PATCH = ("diff --git a/calc.py b/calc.py\n"
         "--- a/calc.py\n+++ b/calc.py\n"
         "@@ -1 +1 @@\n-    return a - b\n+    return a + b\n")
SECRET_TASK_TEXT = "SECRET task prose that must never print"


def trajectory(exit_status, instance_id=None, steps=None,
               minutes=None, submission=None, assistant_steps=2):
    info = {"exit_status": exit_status}
    if instance_id is not None:
        info["instance_id"] = instance_id
    if steps is not None:
        info["steps"] = steps
    if minutes is not None:
        info["minutes"] = minutes
    if submission is not None:
        info["submission"] = submission
    messages = [{"role": "system", "content": "sys"},
                {"role": "user", "content": SECRET_TASK_TEXT}]
    for _ in range(assistant_steps):
        messages.append(
            {"role": "assistant", "content": "working",
             "extra": {"actions": [{"command": "ls"}]}})
        messages.append({"role": "user", "content": "output"})
    return {"info": info, "messages": messages}


class RunSummaryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def write_json(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def write_patch(self, name, text=PATCH):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def rows_by_task(self):
        rows, warnings = run_summary.summarize(self.root)
        return {row["task"]: row for row in rows}, warnings

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = run_summary.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_full_batch_table_and_classes(self):
        self.write_json("task-a.traj.json",
                        trajectory("Submitted", steps=5, minutes=3.5))
        self.write_patch("task-a.patch")
        self.write_json(
            "task-b.traj.json",
            trajectory("ContextWindowExceededError", steps=9))
        self.write_patch("task-b.patch", "")
        self.write_json(
            "task-c.traj.json",
            trajectory("ContextWindowExceededError", steps=8))
        self.write_patch("task-c.patch")
        self.write_json("task-d.traj.json",
                        trajectory("RepeatedFormatError", steps=4))
        self.write_patch("task-d.patch")
        self.write_json("task-e.traj.json",
                        trajectory("Submitted", steps=2))
        self.write_patch("task-e.patch", "")

        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertEqual(rows["task-a"]["class"], "HAS_PATCH")
        self.assertEqual(rows["task-b"]["class"], "OVERFLOW_EMPTY")
        self.assertEqual(rows["task-c"]["class"],
                         "OVERFLOW_WITH_PATCH")
        self.assertEqual(rows["task-d"]["class"], "FORMAT_ERROR_END")
        self.assertEqual(rows["task-d"]["patch_bytes"],
                         len(PATCH.encode("utf-8")))
        self.assertEqual(rows["task-e"]["class"],
                         "CLEAN_SUBMIT_EMPTY")
        self.assertEqual(rows["task-a"]["steps"], 5)
        self.assertEqual(rows["task-a"]["minutes"], 3.5)
        self.assertIsNone(rows["task-b"]["minutes"])
        self.assertIsNone(rows["task-a"]["pass"])

        code, out, _ = self.run_main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("| task | exit_status | patch_bytes | "
                      "steps | class | minutes |", out)
        self.assertIn("OVERFLOW_WITH_PATCH", out)
        self.assertNotIn(SECRET_TASK_TEXT, out)

    def test_json_schema_shape(self):
        self.write_json("task-a.traj.json",
                        trajectory("Submitted", steps=5, minutes=3.5))
        self.write_patch("task-a.patch")
        self.write_json("receipt.json", {"tasks": [
            {"task_id": "task-a", "patch_bytes": 999,
             "minutes": 4.25, "passed": True},
            {"task_id": "task-gone", "patch_bytes": 0,
             "minutes": 1.5, "passed": False},
        ]})
        code, out, _ = self.run_main(["--json", str(self.root)])
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertIsInstance(rows, list)
        self.assertEqual([row["task"] for row in rows],
                         ["task-a", "task-gone"])
        for row in rows:
            self.assertEqual(
                set(row),
                {"task", "exit_status", "patch_bytes", "steps",
                 "class", "minutes", "pass"})
        first, gone = rows
        # The patch file's real size wins over the receipt count,
        # and the receipt's minutes and pass marker are used.
        self.assertEqual(first["patch_bytes"],
                         len(PATCH.encode("utf-8")))
        self.assertEqual(first["minutes"], 4.25)
        self.assertIs(first["pass"], True)
        # A receipt row with no trajectory anywhere is MISSING,
        # not dropped and not ERROR.
        self.assertEqual(gone["class"], "MISSING")
        self.assertIsNone(gone["exit_status"])
        self.assertEqual(gone["patch_bytes"], 0)
        self.assertIsNone(gone["steps"])
        self.assertIs(gone["pass"], False)
        self.assertNotIn(SECRET_TASK_TEXT, out)

    def test_missing_trajectory_with_patch_file(self):
        self.write_patch("lonely.patch")
        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertEqual(rows["lonely"]["class"], "MISSING")
        self.assertEqual(rows["lonely"]["patch_bytes"],
                         len(PATCH.encode("utf-8")))
        self.assertIsNone(rows["lonely"]["exit_status"])
        self.assertIsNone(rows["lonely"]["steps"])
        self.assertIsNone(rows["lonely"]["pass"])

    def test_per_task_subdirectories(self):
        self.write_json("task-x/trajectory.json",
                        trajectory("Submitted"))
        self.write_patch("task-x/patch.diff")
        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertEqual(rows["task-x"]["class"], "HAS_PATCH")
        # No info step count, so assistant messages are counted.
        self.assertEqual(rows["task-x"]["steps"], 2)

    def test_instance_id_wins_over_file_name(self):
        self.write_json(
            "whatever.traj.json",
            trajectory("Submitted", instance_id="real-task"))
        self.write_patch("real-task.patch")
        rows, _ = self.rows_by_task()
        self.assertEqual(list(rows), ["real-task"])
        self.assertEqual(rows["real-task"]["class"], "HAS_PATCH")

    def test_receipt_path_hints_pair_files(self):
        self.write_json("logs/abc.json",
                        trajectory("RepeatedFormatError"))
        self.write_patch("logs/def.patch", "")
        self.write_json("receipt.json", {"results": [
            {"task_id": "task-hinted", "minutes": 2.0,
             "trajectory": "logs/abc.json",
             "patch": "logs/def.patch", "result": "fail"},
        ]})
        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertEqual(list(rows), ["task-hinted"])
        self.assertEqual(rows["task-hinted"]["class"],
                         "FORMAT_ERROR_END")
        self.assertEqual(rows["task-hinted"]["patch_bytes"], 0)
        self.assertIs(rows["task-hinted"]["pass"], False)

    def test_submission_fallback_when_no_patch_file(self):
        self.write_json("task-a.traj.json",
                        trajectory("Submitted", submission=PATCH))
        rows, _ = self.rows_by_task()
        self.assertEqual(rows["task-a"]["class"], "HAS_PATCH")
        self.assertEqual(rows["task-a"]["patch_bytes"],
                         len(PATCH.encode("utf-8")))

    def test_no_patch_source_is_error_not_empty(self):
        self.write_json("task-a.traj.json", trajectory("Submitted"))
        rows, _ = self.rows_by_task()
        self.assertEqual(rows["task-a"]["class"], "ERROR")
        self.assertIsNone(rows["task-a"]["patch_bytes"])
        self.assertEqual(rows["task-a"]["exit_status"], "Submitted")

    def test_receipt_byte_count_stands_in_for_patch(self):
        self.write_json("task-a.traj.json",
                        trajectory("ContextWindowExceededError"))
        self.write_json("receipt.json", {"per_task": [
            {"task_id": "task-a", "patch_bytes": 321,
             "steps": 7, "minutes": 6.0},
        ]})
        rows, _ = self.rows_by_task()
        self.assertEqual(rows["task-a"]["class"],
                         "OVERFLOW_WITH_PATCH")
        self.assertEqual(rows["task-a"]["patch_bytes"], 321)
        self.assertIsNone(rows["task-a"]["pass"])

    def test_seconds_become_minutes(self):
        data = trajectory("Submitted", submission=PATCH)
        data["info"]["elapsed_seconds"] = 150
        self.write_json("task-a.traj.json", data)
        rows, _ = self.rows_by_task()
        self.assertEqual(rows["task-a"]["minutes"], 2.5)

    def test_malformed_trajectory_degrades_to_error(self):
        (self.root / "task-a.traj.json").write_text(
            "{not json", encoding="utf-8")
        self.write_patch("task-a.patch")
        self.write_json("task-b.traj.json", trajectory("Submitted"))
        self.write_patch("task-b.patch")
        code, out, err = self.run_main([str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("warning:", err)
        self.assertIn("task-a", out)
        self.assertIn("ERROR", out)
        self.assertIn("HAS_PATCH", out)

    def test_missing_fields_dont_crash(self):
        # A trajectory with no info at all, and a receipt row
        # with nothing but an id.
        self.write_json("task-a.traj.json", {"messages": [
            {"role": "assistant", "content": "hi",
             "extra": {"actions": [{"command": "ls"}]}}]})
        self.write_patch("task-a.patch", "")
        self.write_json("receipt.json",
                        {"tasks": [{"task_id": "task-b"}]})
        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertIsNone(rows["task-a"]["exit_status"])
        self.assertEqual(rows["task-a"]["steps"], 1)
        self.assertEqual(rows["task-b"]["class"], "MISSING")
        self.assertIsNone(rows["task-b"]["patch_bytes"])
        self.assertIsNone(rows["task-b"]["minutes"])
        self.assertIsNone(rows["task-b"]["pass"])

    def test_task_prose_in_receipt_isnt_used_as_id_or_printed(self):
        self.write_json("receipt.json", {"tasks": [
            {"task": SECRET_TASK_TEXT, "patch_bytes": 0},
        ]})
        code, out, err = self.run_main([str(self.root)])
        self.assertNotIn(SECRET_TASK_TEXT, out)
        self.assertNotIn(SECRET_TASK_TEXT, err)
        self.assertEqual(code, 1)  # row without an id is warned

    def test_empty_directory(self):
        code, out, _ = self.run_main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("| task |", out)
        self.assertEqual(len(out.strip().splitlines()), 2)
        code, out, _ = self.run_main(["--json", str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), [])

    def test_not_a_directory_exits_2(self):
        code, out, err = self.run_main(
            [str(self.root / "does-not-exist")])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("isn't a directory", err)

    def test_unrelated_json_is_ignored(self):
        self.write_json("config.json", {"model": "whatever"})
        self.write_json("task-a.traj.json", trajectory("Submitted"))
        self.write_patch("task-a.patch")
        rows, warnings = self.rows_by_task()
        self.assertEqual(warnings, [])
        self.assertEqual(list(rows), ["task-a"])


if __name__ == "__main__":
    unittest.main()
