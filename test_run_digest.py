#!/usr/bin/env python3
"""Tests for run_digest.py. Synthetic fixtures only."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import run_digest


def traj(exit_status="Submitted", api_calls=3, obs=(10, 20)):
    messages = [
        {"role": "system", "content": "s" * 5},
        {"role": "user", "content": "u" * 5},
    ]
    for size in obs:
        messages.append({
            "role": "assistant", "content": "a",
            "tool_calls": [{"x": 1}],
            "extra": {"actions": [{"command": "ls"}]},
        })
        messages.append({"role": "user",
                         "content": "o" * size})
    return {
        "messages": messages,
        "info": {"exit_status": exit_status,
                 "model_stats": {"api_calls": api_calls}},
    }


def receipt(tasks=None):
    if tasks is None:
        tasks = {
            "T1": {"rc": 0, "patch_bytes": 120,
                   "minutes": 9.5},
            "T2": {"rc": 1, "patch_bytes": 0,
                   "minutes": 21},
        }
    return {
        "steps": 40, "passed": 1, "total_min": 30.5,
        "tasks": tasks, "t4k_applied": False,
        "f4_applied": True, "f4_base_sha": "aaa",
        "f4_new_sha": "bbb",
        "mini_swe_agent_version": "x",
        "vram_after_load": 123,
    }


class DigestCase(unittest.TestCase):
    def run_dir(self, files):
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
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run_digest.main([str(root)])
        return code, out.getvalue(), err.getvalue()


class TestHappyPath(DigestCase):
    def test_join_and_summary(self):
        code, out, _ = self.run_dir({
            "canary-receipt.json": receipt(),
            "T1.json": traj(),
            "T2.json": traj(
                exit_status="ContextWindowExceededError",
                api_calls=2, obs=(100,)),
        })
        self.assertEqual(code, 0)
        self.assertIn("T1: rc=0 patch_bytes=120 "
                      "minutes=9.5 exit_status=Submitted "
                      "steps=2 api_calls=3 overflow=no "
                      "observations=4 mean_obs_chars=10.0 "
                      "max_obs_chars=20", out)
        self.assertIn("overflow=yes", out)
        self.assertIn("summary: tasks=2 receipt_tasks=2 "
                      "steps=40 passed=1 total_min=30.5 "
                      "t4k_applied=no f4_applied=yes "
                      "overflow_tasks=1 submitted_tasks=1",
                      out)
        self.assertIn("self_check=ok", out)
        self.assertNotIn("aaa", out)

    def test_stem_suffix_match(self):
        code, out, _ = self.run_dir({
            "canary-receipt.json": receipt(),
            "run-T1.json": traj(),
            "x_T2.traj.json": traj(),
        })
        self.assertEqual(code, 0)
        self.assertIn("rc=0", out)
        self.assertIn("unmatched_trajectories=0", out)

    def test_list_form_receipt_tasks(self):
        data = receipt(tasks=[
            {"task": "T1", "rc": 0, "patch_bytes": 5,
             "minutes": 3},
            {"task": "T2", "rc": 1, "patch_bytes": 0,
             "minutes": 4},
        ])
        code, out, _ = self.run_dir({
            "canary-receipt.json": data,
            "T1.json": traj(), "T2.json": traj(),
        })
        self.assertEqual(code, 0)
        self.assertIn("patch_bytes=5", out)

    def test_non_trajectory_json_skipped(self):
        code, out, _ = self.run_dir({
            "canary-receipt.json": receipt(),
            "T1.json": traj(), "T2.json": traj(),
            "notes.json": {"hello": 1},
        })
        self.assertEqual(code, 0)
        self.assertIn("skipped_non_trajectory_json=1", out)


class TestUnmatched(DigestCase):
    def test_unmatched_both_sides_still_print(self):
        code, out, _ = self.run_dir({
            "canary-receipt.json": receipt(),
            "T1.json": traj(), "T9.json": traj(),
        })
        self.assertEqual(code, 0)
        self.assertIn("T9: rc=unknown", out)
        self.assertIn("T2: rc=1 patch_bytes=0 minutes=21 "
                      "exit_status=unknown", out)
        self.assertIn("unmatched_trajectories=1", out)
        self.assertIn("unmatched_receipt_tasks=1", out)

    def test_missing_receipt_fails_but_prints(self):
        code, out, _ = self.run_dir({"T1.json": traj()})
        self.assertEqual(code, 2)
        self.assertIn("receipt=missing", out)
        self.assertIn("T1: rc=unknown", out)


class TestFailClosed(DigestCase):
    def test_invalid_json(self):
        code, _, err = self.run_dir({
            "canary-receipt.json": receipt(),
            "T1.json": "{not json", "T2.json": traj(),
        })
        self.assertEqual(code, 2)
        self.assertIn("T1", err)

    def test_zero_observations(self):
        empty = {"messages": [
            {"role": "assistant", "content": "a"}],
            "info": {"exit_status": "Submitted"}}
        code, _, err = self.run_dir({
            "canary-receipt.json": receipt(),
            "T1.json": empty, "T2.json": traj(),
        })
        self.assertEqual(code, 2)
        self.assertIn("no observations", err)

    def test_malformed_receipt(self):
        code, _, err = self.run_dir({
            "canary-receipt.json": {"tasks": 7},
            "T1.json": traj(),
        })
        self.assertEqual(code, 2)
        self.assertIn("canary-receipt.json", err)

    def test_missing_directory(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run_digest.main(["/nonexistent-xyz"])
        self.assertEqual(code, 2)

    def test_ambiguous_match(self):
        data = receipt(tasks={
            "T1": {"rc": 0, "patch_bytes": 1,
                   "minutes": 1},
            "run-T1": {"rc": 1, "patch_bytes": 2,
                       "minutes": 2},
        })
        code, _, err = self.run_dir({
            "canary-receipt.json": data,
            "run-T1.json": traj(),
        })
        self.assertEqual(code, 2)
        self.assertIn("two receipt", err)


class TestUnits(unittest.TestCase):
    def test_exit_token_sanitizer(self):
        self.assertEqual(
            run_digest.fmt_exit("Submitted"), "Submitted")
        self.assertEqual(
            run_digest.fmt_exit("some free text here"),
            "other")
        self.assertEqual(run_digest.fmt_exit(None),
                         "unknown")
        self.assertEqual(
            run_digest.fmt_exit("x" * 41), "other")

    def test_overflow_spellings(self):
        self.assertTrue(run_digest.contains_overflow(
            "context_window_exceeded_error"))
        self.assertFalse(run_digest.contains_overflow(
            "Submitted"))
        self.assertFalse(run_digest.contains_overflow(None))

    def test_content_length_parts(self):
        self.assertEqual(
            run_digest.content_length(
                [{"text": "abc"}, "de",
                 {"content": [{"text": "f"}]}]),
            (6, 0))
        self.assertEqual(run_digest.content_length(None),
                         (0, 0))
        self.assertEqual(run_digest.content_length(7),
                         (0, 1))

    def test_bool_is_not_a_number(self):
        summary, tasks = run_digest.parse_receipt(
            receipt(tasks={"T1": {"rc": True,
                                  "patch_bytes": 1,
                                  "minutes": 1}}))
        self.assertIsNone(tasks["T1"]["rc"])

    def test_duplicate_receipt_label_rejected(self):
        with self.assertRaises(ValueError):
            run_digest.parse_receipt(receipt(tasks=[
                {"task": "T1", "rc": 0},
                {"task": "T1", "rc": 1},
            ]))

    def test_steps_count_assistant_once(self):
        result = run_digest.analyze_trajectory(traj())
        self.assertEqual(result["steps"], 2)
        self.assertEqual(result["observations"], 4)


if __name__ == "__main__":
    unittest.main()
