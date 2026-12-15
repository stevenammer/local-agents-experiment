#!/usr/bin/env python3
"""Tests for repeat_counter.py. Fake trajectories only.

Real trajectories are NOT OPENED here, and every shape variant
below is UNTESTED against a real capture.

Run: python3 -m unittest test_repeat_counter -v
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import repeat_counter as rc


def traj(commands, shape="messages"):
    messages = [
        {"role": "assistant",
         "extra": {"actions": [{"command": c}]}}
        for c in commands]
    if shape == "bare":
        return messages
    return {shape: messages}


def run_main(paths):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rc.main([str(p) for p in paths])
    return code, out.getvalue(), err.getvalue()


class CountTests(unittest.TestCase):
    def test_no_repeats(self):
        counts = rc.count_repeats(traj(["ls", "pwd", "whoami"]))
        self.assertEqual(counts["total"], 3)
        self.assertEqual(counts["distinct"], 3)
        self.assertEqual(counts["repeat_events"], 0)
        self.assertEqual(counts["distinct_repeated"], 0)
        self.assertEqual(counts["max_count"], 1)
        self.assertEqual(counts["repeat_rate"], 0.0)
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_simple_repeats(self):
        counts = rc.count_repeats(
            traj(["ls", "pwd", "ls", "ls", "pwd"]))
        self.assertEqual(counts["total"], 5)
        self.assertEqual(counts["distinct"], 2)
        self.assertEqual(counts["repeat_events"], 3)
        self.assertEqual(counts["distinct_repeated"], 2)
        self.assertEqual(counts["max_count"], 3)
        self.assertAlmostEqual(counts["repeat_rate"], 0.6)

    def test_stale_repeat_no_edit_between(self):
        counts = rc.count_repeats(
            traj(["pytest -x", "ls", "pytest -x"]))
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["stale_repeat_events"], 1)
        self.assertEqual(counts["back_to_back"], 0)

    def test_repeat_after_edit_is_not_stale(self):
        counts = rc.count_repeats(traj([
            "pytest -x",
            "sed -i 's/a/b/' app.py",
            "pytest -x",
        ]))
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_redirect_write_counts_as_edit(self):
        counts = rc.count_repeats(traj([
            "pytest -x",
            "cat > app.py <<'EOF'\nprint(1)\nEOF",
            "pytest -x",
        ]))
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_dev_null_redirect_is_not_an_edit(self):
        counts = rc.count_repeats(traj([
            "pytest -x",
            "grep -r needle . 2>/dev/null",
            "pytest -x",
        ]))
        self.assertEqual(counts["stale_repeat_events"], 1)

    def test_back_to_back_repeat(self):
        counts = rc.count_repeats(
            traj(["ls", "ls", "ls", "pwd"]))
        self.assertEqual(counts["repeat_events"], 2)
        self.assertEqual(counts["back_to_back"], 2)
        self.assertEqual(counts["stale_repeat_events"], 2)

    def test_repeated_edit_command_is_not_stale(self):
        counts = rc.count_repeats(traj([
            "sed -i 's/a/b/' app.py",
            "ls",
            "sed -i 's/a/b/' app.py",
        ]))
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_strip_only_exact_match(self):
        counts = rc.count_repeats(
            traj([" ls ", "ls", "ls -la"]))
        self.assertEqual(counts["total"], 3)
        self.assertEqual(counts["distinct"], 2)
        self.assertEqual(counts["repeat_events"], 1)

    def test_empty_trajectory(self):
        for data in ({"messages": []}, [], {"history": []}):
            counts = rc.count_repeats(data)
            self.assertEqual(counts["total"], 0)
            self.assertEqual(counts["max_count"], 0)
            self.assertEqual(counts["repeat_rate"], 0.0)
            self.assertEqual(counts["stale_rate"], 0.0)

    def test_blank_commands_ignored(self):
        counts = rc.count_repeats(traj(["", "   ", "ls"]))
        self.assertEqual(counts["total"], 1)

    def test_non_assistant_messages_ignored(self):
        data = {"messages": [
            {"role": "user",
             "extra": {"actions": [{"command": "ls"}]}},
            {"role": "assistant",
             "extra": {"actions": [{"command": "ls"}]}},
        ]}
        self.assertEqual(rc.count_repeats(data)["total"], 1)


class ShapeTests(unittest.TestCase):
    def test_shape_variants(self):
        for shape in ("messages", "trajectory", "history",
                      "bare"):
            counts = rc.count_repeats(
                traj(["ls", "ls"], shape=shape))
            self.assertEqual(counts["total"], 2, shape)
            self.assertEqual(counts["repeat_events"], 1, shape)

    def test_cmd_key_variant(self):
        data = {"messages": [
            {"role": "assistant",
             "extra": {"actions": [{"cmd": "ls"}]}},
            {"role": "assistant",
             "extra": {"actions": [{"cmd": "ls"}]}},
        ]}
        self.assertEqual(rc.count_repeats(data)["repeat_events"], 1)

    def test_tool_calls_variants(self):
        data = {"messages": [
            {"role": "assistant",
             "tool_calls": [{"command": "ls"}]},
            {"role": "assistant",
             "tool_calls": [{"function": {
                 "arguments": json.dumps({"command": "ls"})}}]},
            {"role": "assistant",
             "tool_calls": [{"function": {
                 "arguments": {"command": "pwd"}}}]},
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 3)
        self.assertEqual(counts["repeat_events"], 1)

    def test_fenced_block_fallback(self):
        data = {"messages": [
            {"role": "assistant",
             "content": "trying:\n```bash\nls\n```"},
            {"role": "assistant",
             "content": "again:\n```bash\nls\n```"},
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["repeat_events"], 1)

    def test_no_messages_list_raises(self):
        with self.assertRaises(ValueError):
            rc.count_repeats({"nope": []})


class MainTests(unittest.TestCase):
    def write(self, directory, name, data):
        path = Path(directory) / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_multiple_files_one_line_each(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "run_a.json", traj(["ls", "ls"]))
            b = self.write(tmp, "run_b.json", traj(["ls", "pwd"]))
            code, out, err = run_main([a, b])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("run_a.json: "))
        self.assertIn("repeat_events=1", lines[0])
        self.assertIn("repeat_events=0", lines[1])

    def test_output_is_sanitized(self):
        secret = "cat /private/secret_marker_file.txt"
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "run_a.json",
                           traj([secret, secret]))
            code, out, err = run_main([a])
        self.assertEqual(code, 0)
        self.assertNotIn("secret_marker", out)
        self.assertNotIn("cat", out)
        self.assertIn("repeat_events=1", out)

    def test_bad_input_exit_2_good_files_still_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = self.write(tmp, "good.json", traj(["ls"]))
            bad = self.write(tmp, "bad.json", "not json {")
            missing = Path(tmp) / "missing.json"
            code, out, err = run_main([good, bad, missing])
        self.assertEqual(code, 2)
        self.assertIn("good.json: total=1", out)
        self.assertIn("bad.json", err)
        self.assertIn("missing.json", err)

    def test_wrong_shape_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "odd.json", {"nope": 1})
            code, out, err = run_main([a])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("messages list", err)

    def test_empty_file_trajectory_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "empty.json", {"messages": []})
            code, out, err = run_main([a])
        self.assertEqual(code, 0)
        self.assertIn("empty.json: total=0", out)
        self.assertIn("repeat_rate=0.000", out)


if __name__ == "__main__":
    unittest.main()
