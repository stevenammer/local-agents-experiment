#!/usr/bin/env python3
"""Tests for TRAJECTORY_ANALYZER.py, using a fake trajectory.

The fake file is invented for these tests. It isn't a real run, and it
doesn't prove the analyzer matches your install's exact message shapes.
Run it with: python3 -m unittest test_trajectory_analyzer -v
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import TRAJECTORY_ANALYZER as ta


def fake_trajectory():
    """A small invented trajectory in the mini-swe-agent-1.1 shape."""
    big_output = "x" * 500
    return {
        "trajectory_format": "mini-swe-agent-1.1",
        "info": {
            "mini_version": "0.0.0-fake",
            "exit_status": "Submitted",
            "model_stats": {"api_calls": 3, "instance_cost": 0.03},
        },
        "messages": [
            {"role": "system", "content": "SYS"},
            {"role": "user", "content": "Fix it."},
            {
                "role": "assistant",
                "content": "I'll look first.",
                "extra": {
                    "cost": 0.01,
                    "timestamp": 1000.0,
                    "actions": [{"command": "ls -la"}],
                    "response": {"usage": {"prompt_tokens": 10,
                                            "completion_tokens": 5}},
                },
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"returncode": 0, "output": "file.py"}
                ) + "\n[meter] call 1",
            },
            {
                "role": "assistant",
                "content": "Now I'll commit.",
                "extra": {
                    "cost": 0.02,
                    "timestamp": 1005.0,
                    "actions": [{"command": "git add -A && git commit -m fix"}],
                    "response": {"usage": {"prompt_tokens": 20,
                                            "completion_tokens": 7,
                                            "note": "not numeric"}},
                },
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"returncode": 0, "output": big_output}
                ),
            },
            {
                "role": "assistant",
                "content": "Done.",
                "extra": {"cost": 0.0, "timestamp": 1010.0, "actions": []},
            },
        ],
    }


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.data = fake_trajectory()
        self.result = ta.analyze(self.data, top=5)

    def test_model_stats_passthrough(self):
        self.assertEqual(self.result["model_stats"]["api_calls"], 3)
        self.assertEqual(self.result["model_stats"]["instance_cost"], 0.03)
        self.assertEqual(self.result["warnings"], [])

    def test_per_message_sizes_and_cumulative(self):
        rows = self.result["rows"]
        self.assertEqual(rows[0]["chars"], 3)
        self.assertEqual(rows[0]["cumulative_chars"], 3)
        self.assertEqual(rows[1]["chars"], len("Fix it."))
        running = 0
        for row, message in zip(rows, self.data["messages"]):
            running += len(message["content"])
            self.assertEqual(row["chars"], len(message["content"]))
            self.assertEqual(row["cumulative_chars"], running)
        self.assertEqual(self.result["total_chars"], running)

    def test_kinds_and_largest_observations(self):
        kinds = [row["kind"] for row in self.result["rows"]]
        self.assertEqual(
            kinds,
            ["system", "task", "assistant", "observation",
             "assistant", "observation", "assistant"],
        )
        largest = self.result["largest_observations"]
        self.assertEqual([row["index"] for row in largest], [5, 3])
        self.assertGreater(largest[0]["chars"], largest[1]["chars"])

    def test_top_limits_largest(self):
        result = ta.analyze(self.data, top=1)
        self.assertEqual(len(result["largest_observations"]), 1)
        self.assertEqual(result["largest_observations"][0]["index"], 5)

    def test_git_commit_in_action(self):
        git = self.result["git_commit"]
        self.assertEqual(git["action_message_indexes"], [4])
        self.assertEqual(git["prose_only_message_indexes"], [])
        self.assertIn("yes", git["verdict"])

    def test_git_commit_prose_only_is_unverified(self):
        data = fake_trajectory()
        data["messages"][4]["extra"]["actions"] = [{"command": "ls"}]
        data["messages"][4]["content"] = "I should run git commit later."
        result = ta.analyze(data)
        self.assertEqual(result["git_commit"]["action_message_indexes"], [])
        self.assertEqual(result["git_commit"]["prose_only_message_indexes"], [4])
        self.assertIn("UNVERIFIED", result["git_commit"]["verdict"])

    def test_git_commit_in_task_or_observation_doesnt_count(self):
        data = fake_trajectory()
        data["messages"][1]["content"] = "Please git commit when done."
        data["messages"][4]["extra"]["actions"] = [{"command": "ls"}]
        data["messages"][5]["content"] = json.dumps(
            {"returncode": 0, "output": "docs say git commit here"}
        )
        result = ta.analyze(data)
        self.assertEqual(result["git_commit"]["action_message_indexes"], [])
        self.assertEqual(result["git_commit"]["prose_only_message_indexes"], [])
        self.assertIn("no match", result["git_commit"]["verdict"])

    def test_extra_cost_and_usage_totals(self):
        self.assertAlmostEqual(self.result["extra_cost_total"], 0.03)
        self.assertEqual(self.result["extra_cost_messages"], 3)
        usage = self.result["usage"]
        self.assertEqual(usage["responses_seen"], 2)
        self.assertEqual(usage["usage_dicts_seen"], 2)
        self.assertEqual(
            usage["totals_by_key_as_found"],
            {"prompt_tokens": 30, "completion_tokens": 12},
        )

    def test_format_mismatch_warns(self):
        data = fake_trajectory()
        data["trajectory_format"] = "something-else"
        result = ta.analyze(data)
        self.assertTrue(any("UNVERIFIED" in w for w in result["warnings"]))

    def test_missing_messages_raises(self):
        with self.assertRaises(ValueError):
            ta.analyze({"info": {}})
        with self.assertRaises(ValueError):
            ta.analyze(["not", "a", "dict"])

    def test_list_content_parts_are_counted(self):
        data = fake_trajectory()
        data["messages"][0]["content"] = [
            {"type": "text", "text": "AB"},
            {"type": "text", "text": "CDE"},
        ]
        result = ta.analyze(data)
        self.assertEqual(result["rows"][0]["chars"], 5)

    def test_report_mentions_the_required_outputs(self):
        report = ta.format_report(self.result)
        self.assertIn("Per-message sizes", report)
        self.assertIn("Largest observations", report)
        self.assertIn("Cumulative character count", report)
        self.assertIn("Ran git commit: yes", report)


class CliTests(unittest.TestCase):
    def write_temp(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".traj.json", delete=False, encoding="utf-8"
        )
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_cli_text_and_json_exit_zero(self):
        path = self.write_temp(json.dumps(fake_trajectory()))
        self.assertEqual(ta.main([path]), 0)
        self.assertEqual(ta.main([path, "--json", "--top", "2"]), 0)

    def test_cli_bad_json_and_missing_file_exit_two(self):
        path = self.write_temp("{not json")
        self.assertEqual(ta.main([path]), 2)
        self.assertEqual(ta.main([path + ".missing"]), 2)


if __name__ == "__main__":
    unittest.main()
