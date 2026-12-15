"""Tests for repeat_command_detector.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import repeat_command_detector as tool


def traj(commands):
    messages = [{"role": "user", "content": "prompt"}]
    for command in commands:
        messages.append({
            "role": "assistant", "content": "",
            "extra": {"actions": [{"command": command}]}})
        messages.append({"role": "user", "content": "out"})
    return {"messages": messages}


class RepeatCommandDetectorTests(unittest.TestCase):
    def test_finds_triple_repeat(self):
        data = traj(["ls", "pytest -q", "ls", "cat x", "ls"])
        repeats = tool.find_repeats(data)
        self.assertEqual(len(repeats), 1)
        self.assertEqual(repeats[0]["command"], "ls")
        self.assertEqual(repeats[0]["count"], 3)
        self.assertEqual(repeats[0]["steps"], [1, 3, 5])

    def test_two_repeats_not_reported_by_default(self):
        self.assertEqual(tool.find_repeats(traj(["ls", "ls"])), [])
        self.assertEqual(
            len(tool.find_repeats(traj(["ls", "ls"]), 2)), 1)

    def test_sorted_by_count_then_first_step(self):
        data = traj(["b", "a", "b", "a", "b", "a", "a"])
        repeats = tool.find_repeats(data)
        self.assertEqual([r["command"] for r in repeats],
                         ["a", "b"])
        self.assertEqual(repeats[0]["count"], 4)

    def test_near_duplicates_do_not_count(self):
        data = traj(["ls src", "ls tests", "ls  src"])
        self.assertEqual(tool.find_repeats(data), [])

    def test_surrounding_whitespace_stripped(self):
        data = traj(["ls", "  ls  ", "ls\n"])
        self.assertEqual(tool.find_repeats(data)[0]["count"], 3)

    def test_same_command_twice_in_one_step(self):
        data = {"messages": [
            {"role": "user", "content": "prompt"},
            {"role": "assistant", "content": "",
             "extra": {"actions": [{"command": "ls"},
                                   {"command": "ls"},
                                   {"command": "ls"}]}},
        ]}
        repeats = tool.find_repeats(data)
        self.assertEqual(repeats[0]["steps"], [1, 1, 1])

    def test_long_command_truncated(self):
        command = "echo " + "x" * 500
        repeats = tool.find_repeats(traj([command] * 3))
        self.assertTrue(repeats[0]["command"].endswith("..."))
        self.assertLessEqual(len(repeats[0]["command"]), 203)

    def test_tool_calls_variant(self):
        message = {"role": "assistant", "content": "",
                   "tool_calls": [{"command": "ls"}]}
        data = {"messages": [{"role": "user", "content": "p"}]
                + [dict(message) for _ in range(3)]}
        self.assertEqual(tool.find_repeats(data)[0]["count"], 3)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text(json.dumps(traj(["ls"] * 3)))
            self.assertEqual(tool.main([str(path)]), 1)
            path.write_text(json.dumps(traj(["ls", "pwd"])))
            self.assertEqual(tool.main([str(path)]), 0)
            self.assertEqual(
                tool.main([str(path), "--min-count", "1"]), 2)
        self.assertEqual(tool.main(["/nope.json"]), 2)

    def test_no_messages_list_raises(self):
        with self.assertRaises(ValueError):
            tool.find_repeats({"nope": 1})


if __name__ == "__main__":
    unittest.main()
