#!/usr/bin/env python3
"""Tests for test_not_found_probe.py. Synthetic only."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import test_not_found_probe as probe


def traj(observations, opening="system prompt"):
    messages = [{"role": "system", "content": opening},
                {"role": "user", "content": "task"}]
    for text in observations:
        messages.append({
            "role": "assistant", "content": "run it",
            "extra": {"actions": [{"command": "pytest"}]},
        })
        messages.append({"role": "user", "content": text})
    return {"messages": messages,
            "info": {"exit_status": "Submitted"}}


class ProbeCase(unittest.TestCase):
    def run_tool(self, files, args):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, str):
                path.write_text(data, encoding="utf-8")
            else:
                path.write_text(json.dumps(data),
                                encoding="utf-8")
        argv = [arg if arg.startswith("-")
                or arg in ("no tests ran",)
                else str(root / arg) for arg in args]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = probe.main(argv)
        return code, out.getvalue(), err.getvalue()


class TestCounting(ProbeCase):
    def test_counts_and_first_step(self):
        code, out, _ = self.run_tool(
            {"T1.json": traj([
                "all good",
                "ERROR: not found: tests/x.py",
                "no tests ran in 0.01s",
                "passed",
            ])},
            ("T1.json",))
        self.assertEqual(code, 0)
        self.assertIn("default guesses, NOT OPENED", out)
        self.assertIn("T1: observations=4 "
                      "opening_messages=2 matching=2 "
                      "first_step=2", out)
        self.assertIn("self_check=ok", out)
        self.assertNotIn("tests/x.py", out)

    def test_zero_matches_is_not_failure(self):
        code, out, _ = self.run_tool(
            {"T1.json": traj(["passed", "passed"])},
            ("T1.json",))
        self.assertEqual(code, 0)
        self.assertIn("matching=0 first_step=none", out)

    def test_opening_and_assistant_not_searched(self):
        data = traj(["passed"],
                    opening="no tests ran is a phrase")
        data["messages"][2]["content"] = "no tests ran"
        code, out, _ = self.run_tool(
            {"T1.json": data}, ("T1.json",))
        self.assertEqual(code, 0)
        self.assertIn("matching=0", out)

    def test_custom_phrase_replaces_defaults(self):
        code, out, _ = self.run_tool(
            {"T1.json": traj(["no tests ran",
                              "custom marker here"])},
            ("--phrase", "no tests ran", "T1.json"))
        self.assertEqual(code, 0)
        self.assertIn("phrases (supplied)", out)
        self.assertIn("matching=1", out)
        self.assertIn("phrase_counts=1:1", out)

    def test_case_insensitive_and_multi_phrase(self):
        code, out, _ = self.run_tool(
            {"T1.json": traj(
                ["NO TESTS RAN, collected 0 items"])},
            ("T1.json",))
        self.assertEqual(code, 0)
        self.assertIn("matching=1", out)
        self.assertIn("1:1", out)
        self.assertIn("5:1", out)

    def test_directory_and_skip(self):
        code, out, _ = self.run_tool(
            {"run/T1.json": traj(["passed"]),
             "run/canary-receipt.json": {"tasks": {}}},
            ("run",))
        self.assertEqual(code, 0)
        self.assertIn("skipped_non_trajectory_json=1", out)


class TestFailClosed(ProbeCase):
    def test_invalid_json(self):
        code, _, err = self.run_tool(
            {"T1.json": "{bad"}, ("T1.json",))
        self.assertEqual(code, 2)
        self.assertIn("T1", err)

    def test_no_eligible_observations(self):
        data = {"messages": [
            {"role": "assistant", "content": "a"}]}
        code, _, err = self.run_tool(
            {"T1.json": data}, ("T1.json",))
        self.assertEqual(code, 2)
        self.assertIn("no eligible", err)

    def test_all_skipped(self):
        code, _, _ = self.run_tool(
            {"notes.json": {"x": 1}}, ("notes.json",))
        self.assertEqual(code, 2)

    def test_empty_phrase(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = probe.main(["--phrase", " ", "x.json"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
