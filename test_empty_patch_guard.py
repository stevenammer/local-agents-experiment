#!/usr/bin/env python3
"""Offline tests for empty_patch_guard.py.

Fixture cases use the queue 7 fixtures when they're present; the
rest build small synthetic trajectories in the same modeled shape.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import empty_patch_guard as guard

FIXTURES = (Path(__file__).resolve().parent
            / "../../night-queue7/out/fixtures")

PATCH = ("diff --git a/calc.py b/calc.py\n"
         "--- a/calc.py\n+++ b/calc.py\n"
         "@@ -1 +1 @@\n-    return a - b\n+    return a + b\n")


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def trajectory(exit_status=None, last_assistant=None, error=None,
               submission=None, tail=None):
    info = {}
    if exit_status is not None:
        info["exit_status"] = exit_status
    if error is not None:
        info["error"] = error
    if submission is not None:
        info["submission"] = submission
    messages = [{"role": "system", "content": "sys"},
                {"role": "user", "content": "the task"},
                {"role": "assistant", "content": "looking",
                 "extra": {"actions": [{"command": "cat calc.py"}]}},
                {"role": "user",
                 "content": '{"returncode": 0, "output": "x"}'}]
    if last_assistant is not None:
        messages.append(last_assistant)
    if tail is not None:
        messages.append(tail)
    return {"info": info, "messages": messages}


def submit_message():
    return {"role": "assistant", "content": "done, submitting",
            "extra": {"actions": [
                {"command": "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"}]}}


class ClassifyTests(unittest.TestCase):
    def test_nonempty_patch_wins_over_any_ending(self):
        data = trajectory(exit_status="context_overflow (modeled value)")
        result = guard.classify(data, PATCH)
        self.assertEqual(result["class"], "HAS_PATCH")
        self.assertIn("wasn't a clean submit", result["reason"])

    def test_whitespace_patch_is_empty(self):
        data = trajectory(exit_status="submitted (modeled value)")
        result = guard.classify(data, "  \n\n")
        self.assertEqual(result["class"], "CLEAN_SUBMIT_EMPTY")

    def test_clean_submit_by_status(self):
        data = trajectory(exit_status="submitted (modeled value)")
        self.assertEqual(guard.classify(data, "")["class"],
                         "CLEAN_SUBMIT_EMPTY")

    def test_clean_submit_by_submit_command(self):
        data = trajectory(last_assistant=submit_message())
        result = guard.classify(data, "")
        self.assertEqual(result["class"], "CLEAN_SUBMIT_EMPTY")
        self.assertEqual(result["exit_status"], "unknown")

    def test_overflow_by_status(self):
        data = trajectory(
            exit_status="context_overflow (modeled value)",
            error="maximum context length exceeded (modeled wording)")
        self.assertEqual(guard.classify(data, "")["class"],
                         "OVERFLOW_EMPTY")

    def test_overflow_by_error_without_status(self):
        data = trajectory(
            error="This model's maximum context length is 32768 tokens")
        self.assertEqual(guard.classify(data, "")["class"],
                         "OVERFLOW_EMPTY")

    def test_no_toolcall_by_status(self):
        data = trajectory(exit_status="FormatError")
        self.assertEqual(guard.classify(data, "")["class"],
                         "NO_TOOLCALL_END")

    def test_no_toolcall_by_not_executed_phrase(self):
        data = trajectory(
            last_assistant={"role": "assistant",
                            "content": "Here's my summary of the fix."},
            tail={"role": "user",
                  "content": "Error: action was not executed"})
        self.assertEqual(guard.classify(data, "")["class"],
                         "NO_TOOLCALL_END")

    def test_no_toolcall_by_prose_ending(self):
        data = trajectory(
            last_assistant={"role": "assistant",
                            "content": "The tests pass, so it's fixed."})
        self.assertEqual(guard.classify(data, "")["class"],
                         "NO_TOOLCALL_END")

    def test_prose_with_tool_calls_is_not_no_toolcall(self):
        data = trajectory(
            last_assistant={"role": "assistant", "content": "fixing",
                            "tool_calls": [{"id": "1"}]})
        self.assertEqual(guard.classify(data, "")["class"], "ERROR")

    def test_unrecognized_ending_is_error_not_a_guess(self):
        data = trajectory(exit_status="LimitsExceeded")
        result = guard.classify(data, "")
        self.assertEqual(result["class"], "ERROR")
        self.assertEqual(result["exit_status"], "LimitsExceeded")

    def test_no_assistant_at_all_is_error(self):
        data = {"info": {}, "messages": [
            {"role": "user", "content": "the task"}]}
        self.assertEqual(guard.classify(data, "")["class"], "ERROR")

    def test_submission_mismatch_is_flagged(self):
        data = trajectory(exit_status="submitted (modeled value)",
                          submission=PATCH)
        result = guard.classify(data, "")
        self.assertEqual(result["class"], "CLEAN_SUBMIT_EMPTY")
        self.assertIn("disagrees", result["reason"])

    def test_bad_shape_raises(self):
        with self.assertRaises(ValueError):
            guard.classify({"nope": []}, "")

    def test_format_line_is_one_line(self):
        result = guard.classify(
            trajectory(exit_status="submitted\n(modeled)"), "")
        line = guard.format_line(result)
        self.assertNotIn("\n", line)
        self.assertTrue(line.startswith("CLEAN_SUBMIT_EMPTY "))


@unittest.skipUnless(FIXTURES.is_dir(), "queue 7 fixtures missing")
class FixtureTests(unittest.TestCase):
    def test_clean_pass_fixture_has_patch(self):
        data = load_fixture("fixture-clean-pass.json")
        result = guard.classify(data, data["info"]["submission"])
        self.assertEqual(result["class"], "HAS_PATCH")

    def test_overflow_fixture(self):
        data = load_fixture("fixture-context-overflow.json")
        self.assertEqual(guard.classify(data, "")["class"],
                         "OVERFLOW_EMPTY")

    def test_git_commit_fixture_is_clean_submit_empty(self):
        data = load_fixture("fixture-git-commit-empty-diff.json")
        self.assertEqual(guard.classify(data, "")["class"],
                         "CLEAN_SUBMIT_EMPTY")


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = guard.main(argv)
        return code, out.getvalue(), err.getvalue()

    def write_pair(self, directory, data, patch_text):
        traj = Path(directory) / "run.traj.json"
        patch = Path(directory) / "run.patch"
        traj.write_text(json.dumps(data), encoding="utf-8")
        patch.write_text(patch_text, encoding="utf-8")
        return str(traj), str(patch)

    def test_main_exit_codes_by_class(self):
        cases = [
            (trajectory(exit_status="submitted"), PATCH, 0),
            (trajectory(exit_status="submitted"), "", 10),
            (trajectory(exit_status="context_overflow"), "", 11),
            (trajectory(exit_status="FormatError"), "", 12),
            (trajectory(exit_status="LimitsExceeded"), "", 13),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for data, patch_text, want in cases:
                traj, patch = self.write_pair(directory, data, patch_text)
                code, out, _ = self.run_main([traj, patch])
                self.assertEqual(code, want)
                self.assertEqual(len(out.strip().splitlines()), 1)

    def test_main_missing_file_is_input_error(self):
        code, out, err = self.run_main(
            ["/nonexistent/run.traj.json", "/nonexistent/run.patch"])
        self.assertEqual(code, guard.INPUT_ERROR_CODE)
        self.assertTrue(out.startswith("ERROR "))
        self.assertIn("error:", err)

    def test_main_malformed_json_is_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            traj = Path(directory) / "run.traj.json"
            patch = Path(directory) / "run.patch"
            traj.write_text("{not json", encoding="utf-8")
            patch.write_text("", encoding="utf-8")
            code, out, err = self.run_main([str(traj), str(patch)])
        self.assertEqual(code, guard.INPUT_ERROR_CODE)
        self.assertTrue(out.startswith("ERROR "))
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
