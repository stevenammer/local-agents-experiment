"""Tests for observation_hog_report.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import observation_hog_report as tool


def traj(pairs, prompt="p" * 9999):
    messages = [{"role": "user", "content": prompt}]
    for command, observation in pairs:
        messages.append({
            "role": "assistant", "content": "",
            "extra": {"actions": [{"command": command}]}})
        messages.append({"role": "user", "content": observation})
    return {"messages": messages}


class ObservationHogReportTests(unittest.TestCase):
    def test_prompt_not_counted_and_ranking(self):
        data = traj([("ls", "a" * 10), ("cat big", "b" * 500),
                     ("pwd", "c" * 50)])
        hogs = tool.top_observations(data)
        self.assertEqual([h["step"] for h in hogs], [2, 3, 1])
        self.assertEqual(hogs[0]["total_chars"], 500)
        self.assertEqual(hogs[0]["command"], "cat big")

    def test_top_limit(self):
        data = traj([(f"cmd{i}", "x" * i) for i in range(1, 9)])
        self.assertEqual(len(tool.top_observations(data)), 5)
        self.assertEqual(len(tool.top_observations(data, 2)), 2)

    def test_command_truncated_to_80(self):
        data = traj([("echo " + "y" * 200, "out")])
        hogs = tool.top_observations(data)
        self.assertEqual(len(hogs[0]["command"]), 80)

    def test_elided_chars_count_toward_total(self):
        truncated = json.dumps({"output_head": "h",
                                "output_tail": "t",
                                "elided_chars": 100000})
        data = traj([("cat huge", truncated), ("ls", "a" * 500)])
        hogs = tool.top_observations(data)
        self.assertEqual(hogs[0]["step"], 1)
        self.assertEqual(hogs[0]["elided_chars"], 100000)
        self.assertEqual(hogs[0]["total_chars"],
                         hogs[0]["shown_chars"] + 100000)

    def test_observation_without_command(self):
        data = {"messages": [
            {"role": "user", "content": "prompt"},
            {"role": "assistant", "content": "thinking"},
            {"role": "tool", "content": "z" * 20},
        ]}
        hogs = tool.top_observations(data)
        self.assertEqual(len(hogs), 1)
        self.assertIsNone(hogs[0]["command"])
        self.assertIn("no command found",
                      tool.format_report("t.json", hogs))

    def test_no_observations(self):
        data = {"messages": [{"role": "user", "content": "p"}]}
        self.assertEqual(tool.top_observations(data), [])

    def test_content_parts_joined(self):
        data = {"messages": [
            {"role": "user", "content": "prompt"},
            {"role": "assistant", "content": "",
             "extra": {"actions": [{"command": "ls"}]}},
            {"role": "user",
             "content": [{"type": "text", "text": "a" * 30},
                         {"type": "text", "text": "b" * 12}]},
        ]}
        self.assertEqual(
            tool.top_observations(data)[0]["shown_chars"], 42)

    def test_main_multiple_files_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for index in range(2):
                path = Path(tmp) / f"t{index}.json"
                path.write_text(json.dumps(
                    traj([("ls", "a" * 10)])))
                paths.append(str(path))
            self.assertEqual(tool.main(paths), 0)
            self.assertEqual(tool.main(paths + ["--json"]), 0)
            self.assertEqual(
                tool.main(paths + ["--top", "0"]), 2)
        self.assertEqual(tool.main(["/nope.json"]), 2)


if __name__ == "__main__":
    unittest.main()
