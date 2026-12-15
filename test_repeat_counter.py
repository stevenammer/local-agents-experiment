#!/usr/bin/env python3
"""Tests for repeat_counter.py v2. Fake trajectories only.

The both-copies fixture shape is OPENED via doc 39, not
opened directly here: a top-level messages list, assistant
messages carrying the command in tool_calls (function.
arguments is a JSON string holding "command") and again in
extra.actions. No real trajectory was opened for these tests,
so the extraction is UNTESTED against a real capture. The
old single-copy shapes are v1 fallbacks, NOT OPENED.

Run: python3 -m unittest test_repeat_counter -v
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import repeat_counter as rc


def both_copies_message(command):
    """Real shape per doc 39: same command in both places."""
    return {
        "role": "assistant",
        "tool_calls": [{"function": {
            "arguments": json.dumps({"command": command})}}],
        "extra": {"actions": [{"command": command}]},
    }


def extra_only_message(command):
    return {"role": "assistant",
            "extra": {"actions": [{"command": command}]}}


def traj(commands, shape="messages", message=extra_only_message):
    messages = [message(c) for c in commands]
    if shape == "bare":
        return messages
    return {shape: messages}


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rc.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class BothCopiesTests(unittest.TestCase):
    def test_both_copies_count_once_per_message(self):
        # The v1 bug: this fixture showed total 6 and every
        # command as a repeat. v2 counts one per message.
        data = traj(["ls", "pwd", "whoami"],
                    message=both_copies_message)
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 3)
        self.assertEqual(counts["distinct"], 3)
        self.assertEqual(counts["repeat_events"], 0)
        self.assertEqual(counts["candidate_copies"], 6)
        self.assertEqual(counts["both_copies_messages"], 3)
        self.assertEqual(counts["copies_disagree_messages"], 0)
        self.assertFalse(counts["double_count_suspected"])

    def test_same_command_on_two_messages_still_repeats(self):
        # Dedupe is by message index, not by text, so a real
        # re-run on a later message still counts.
        command = "pytest -q tests/test_a.py"
        data = traj([command, "ls", command],
                    message=both_copies_message)
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 3)
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["max_count"], 2)

    def test_disagreeing_copies_count_once_tool_calls_wins(self):
        data = {"messages": [{
            "role": "assistant",
            "tool_calls": [{"function": {"arguments":
                            json.dumps({"command": "ls"})}}],
            "extra": {"actions": [{"command": "pwd"}]},
        }]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(rc.command_sequence(data), ["ls"])
        self.assertEqual(counts["copies_disagree_messages"], 1)

    def test_multiple_tool_calls_one_message_counts_one(self):
        data = {"messages": [{
            "role": "assistant",
            "tool_calls": [
                {"function": {"arguments":
                              json.dumps({"command": "ls"})}},
                {"function": {"arguments":
                              json.dumps({"command": "pwd"})}},
            ],
            "extra": {"actions": [{"command": "ls"}]},
        }]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(rc.command_sequence(data), ["ls"])
        self.assertEqual(counts["extra_candidates_ignored"], 1)
        self.assertEqual(counts["candidate_copies"], 3)

    def test_non_assistant_messages_do_not_count(self):
        data = {"messages": [
            {"role": "user",
             "extra": {"actions": [{"command": "ls"}]}},
            {"role": "tool", "content": "output"},
            both_copies_message("ls"),
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["messages"], 3)
        self.assertEqual(counts["assistant_messages"], 1)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["repeat_events"], 0)


class Doc39ExampleTests(unittest.TestCase):
    """The sanitized example doesn't fit together. Flagged.

    repeat_rate here is repeat_events / total, and
    repeat_events is total - distinct. Doc 39 says 27
    commands, 24 distinct, one command 6 times, 3 other
    pairs, rate about 11%. The first, second and last numbers
    agree: repeat_events = 27 - 24 = 3 and 3 / 27 is about
    11%. The middle numbers don't: one command 6 times plus
    3 pairs gives repeat_events = 5 + 3 = 8, so either the
    total is 32 at 24 distinct (8 / 32 = 25%) or the
    distinct count is 19 at total 27 (8 / 27, about 30%).
    These tests pin each reading on its own. Which figure in
    doc 39 is the wrong one is UNTESTED here; no real
    trajectory was opened.
    """

    def singles(self, n):
        return [f"pytest -q tests/test_{i:02d}.py"
                for i in range(n)]

    def test_headline_numbers_27_total_24_distinct_11_pct(self):
        pairs = ["pytest -q tests/test_p1.py",
                 "pytest -q tests/test_p2.py",
                 "pytest -q tests/test_p3.py"]
        commands = pairs + self.singles(21) + pairs
        data = traj(commands, message=both_copies_message)
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 27)
        self.assertEqual(counts["distinct"], 24)
        self.assertEqual(counts["repeat_events"], 3)
        self.assertEqual(counts["distinct_repeated"], 3)
        self.assertEqual(counts["max_count"], 2)
        self.assertAlmostEqual(counts["repeat_rate"], 3 / 27)
        # Both copies present: 54 candidate copies, 27 counted.
        self.assertEqual(counts["candidate_copies"], 54)
        self.assertEqual(counts["commands_counted"], 27)

    def test_concentration_at_24_distinct_means_32_total(self):
        main = "pytest -q tests/test_main.py"
        pairs = ["pytest -q tests/test_p1.py",
                 "pytest -q tests/test_p2.py",
                 "pytest -q tests/test_p3.py"]
        commands = [main] * 6 + pairs + self.singles(20) + pairs
        data = traj(commands, message=both_copies_message)
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 32)
        self.assertEqual(counts["distinct"], 24)
        self.assertEqual(counts["repeat_events"], 8)
        self.assertEqual(counts["distinct_repeated"], 4)
        self.assertEqual(counts["max_count"], 6)
        self.assertAlmostEqual(counts["repeat_rate"], 0.25)

    def test_concentration_at_27_total_means_19_distinct(self):
        main = "pytest -q tests/test_main.py"
        pairs = ["pytest -q tests/test_p1.py",
                 "pytest -q tests/test_p2.py",
                 "pytest -q tests/test_p3.py"]
        commands = [main] * 6 + pairs + self.singles(15) + pairs
        data = traj(commands, message=both_copies_message)
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 27)
        self.assertEqual(counts["distinct"], 19)
        self.assertEqual(counts["repeat_events"], 8)
        self.assertEqual(counts["distinct_repeated"], 4)
        self.assertEqual(counts["max_count"], 6)
        self.assertAlmostEqual(counts["repeat_rate"], 8 / 27)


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
        counts = rc.count_repeats(traj([
            "pytest -q tests/test_a.py", "ls",
            "pytest -q tests/test_a.py"]))
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["stale_repeat_events"], 1)
        self.assertEqual(counts["back_to_back"], 0)

    def test_repeat_after_edit_is_not_stale(self):
        counts = rc.count_repeats(traj([
            "pytest -q tests/test_a.py",
            "sed -i 's/a/b/' app.py",
            "pytest -q tests/test_a.py",
        ]))
        self.assertEqual(counts["repeat_events"], 1)
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_redirect_write_counts_as_edit(self):
        counts = rc.count_repeats(traj([
            "pytest -q tests/test_a.py",
            "cat > app.py <<'EOF'\nprint(1)\nEOF",
            "pytest -q tests/test_a.py",
        ]))
        self.assertEqual(counts["stale_repeat_events"], 0)

    def test_dev_null_redirect_is_not_an_edit(self):
        counts = rc.count_repeats(traj([
            "pytest -q tests/test_a.py",
            "grep -r needle . 2>/dev/null",
            "pytest -q tests/test_a.py",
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
            self.assertEqual(counts["messages"], 0)

    def test_blank_commands_ignored(self):
        counts = rc.count_repeats(traj(["", "   ", "ls"]))
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["assistant_without_command"], 2)

    def test_assistant_message_without_command(self):
        data = {"messages": [
            {"role": "assistant", "content": "thinking"},
            extra_only_message("ls"),
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["assistant_messages"], 2)
        self.assertEqual(counts["assistant_without_command"], 1)


class ShapeTests(unittest.TestCase):
    def test_shape_variants(self):
        for shape in ("messages", "trajectory", "history",
                      "bare"):
            counts = rc.count_repeats(
                traj(["ls", "ls"], shape=shape))
            self.assertEqual(counts["total"], 2, shape)
            self.assertEqual(counts["repeat_events"], 1, shape)

    def test_old_format_extra_actions_only(self):
        counts = rc.count_repeats(traj(["ls", "ls"]))
        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["candidate_copies"], 2)
        self.assertEqual(counts["both_copies_messages"], 0)
        self.assertEqual(counts["repeat_events"], 1)

    def test_old_format_tool_calls_only(self):
        data = {"messages": [
            {"role": "assistant",
             "tool_calls": [{"function": {"arguments":
                            json.dumps({"command": "ls"})}}]},
            {"role": "assistant",
             "tool_calls": [{"function": {"arguments":
                            json.dumps({"command": "ls"})}}]},
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["both_copies_messages"], 0)
        self.assertEqual(counts["repeat_events"], 1)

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

    def test_two_fenced_blocks_one_message_counts_one(self):
        data = {"messages": [
            {"role": "assistant",
             "content": "```bash\nls\n```\n```bash\npwd\n```"},
        ]}
        counts = rc.count_repeats(data)
        self.assertEqual(counts["total"], 1)
        self.assertEqual(counts["extra_candidates_ignored"], 1)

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

    def test_self_check_reports_messages_vs_commands(self):
        data = {"messages": [
            {"role": "user", "content": "go"},
            both_copies_message("ls"),
            {"role": "tool", "content": "output"},
            both_copies_message("pwd"),
            {"role": "assistant", "content": "done"},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "run_a.json", data)
            code, out, err = run_main(["--self-check", a])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("total=2", lines[0])
        self.assertIn("run_a.json self-check: ", lines[1])
        self.assertIn("messages=5", lines[1])
        self.assertIn("assistant_messages=3", lines[1])
        self.assertIn("commands_counted=2", lines[1])
        self.assertIn("candidate_copies=4", lines[1])
        self.assertIn("both_copies_messages=2", lines[1])
        self.assertIn("assistant_without_command=1", lines[1])
        self.assertIn("double_count_suspected=no", lines[1])

    def test_no_self_check_line_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(
                tmp, "run_a.json",
                traj(["ls"], message=both_copies_message))
            code, out, err = run_main([a])
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertNotIn("self-check", out)

    def test_output_is_sanitized(self):
        marker = "cat /private/marker_file.txt"
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(
                tmp, "run_a.json",
                traj([marker, marker],
                     message=both_copies_message))
            code, out, err = run_main(["--self-check", a])
        self.assertEqual(code, 0)
        self.assertNotIn("marker_file", out)
        self.assertNotIn("cat", out)
        self.assertIn("repeat_events=1", out)

    def test_bad_input_exit_2_good_files_still_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = self.write(tmp, "good.json", traj(["ls"]))
            bad = self.write(tmp, "bad.json", "not json {")
            missing = Path(tmp) / "missing.json"
            code, out, err = run_main(
                ["--self-check", good, bad, missing])
        self.assertEqual(code, 2)
        self.assertIn("good.json: total=1", out)
        self.assertIn("good.json self-check: ", out)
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
            code, out, err = run_main(["--self-check", a])
        self.assertEqual(code, 0)
        self.assertIn("empty.json: total=0", out)
        self.assertIn("repeat_rate=0.000", out)
        self.assertIn("messages=0", out)
        self.assertIn("commands_counted=0", out)


if __name__ == "__main__":
    unittest.main()
