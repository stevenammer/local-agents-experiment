#!/usr/bin/env python3
"""Tests for traj_tokens.py, on fake trajectories only.

Run with: python3 -m unittest test_traj_tokens -v
"""

import json
import os
import tempfile
import unittest

import traj_tokens


def assistant(prompt=None, completion=None):
    message = {"role": "assistant", "content": "fake step"}
    if prompt is not None:
        message["extra"] = {"response": {"usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
        }}}
    return message


WITH_USAGE = {"messages": [
    {"role": "system", "content": "fake"},
    {"role": "user", "content": "fake task"},
    assistant(100, 20),
    {"role": "user", "content": "fake observation"},
    assistant(150, 30),
]}

WITHOUT_USAGE = {"messages": [
    {"role": "user", "content": "fake task"},
    assistant(),
    assistant(),
]}


class SummarizeTest(unittest.TestCase):
    def test_sums_per_step_and_total(self):
        summary = traj_tokens.summarize(WITH_USAGE)
        self.assertEqual(summary["assistant_steps"], 2)
        self.assertEqual(summary["steps_with_usage"], 2)
        self.assertEqual(summary["prompt_tokens"], 250)
        self.assertEqual(summary["completion_tokens"], 50)
        self.assertEqual(summary["total_tokens"], 300)
        self.assertEqual(summary["steps"][0],
                         {"step": 1, "prompt_tokens": 100,
                          "completion_tokens": 20})

    def test_no_usage_says_so(self):
        summary = traj_tokens.summarize(WITHOUT_USAGE)
        self.assertEqual(summary["steps_with_usage"], 0)
        report = traj_tokens.format_report("fake.json", summary)
        self.assertIn("no usage data", report)

    def test_partial_usage_is_called_partial(self):
        data = {"trajectory": [assistant(10, 5), assistant()]}
        summary = traj_tokens.summarize(data)
        self.assertEqual(summary["total_tokens"], 15)
        report = traj_tokens.format_report("fake.json", summary)
        self.assertIn("partial", report)
        self.assertIn("step 2: no usage reported", report)

    def test_top_level_list_and_input_output_spellings(self):
        data = [{"role": "assistant", "extra": {"response": {"usage": {
            "input_tokens": 7, "output_tokens": 3}}}}]
        self.assertEqual(traj_tokens.summarize(data)["total_tokens"], 10)

    def test_no_assistant_messages(self):
        summary = traj_tokens.summarize(
            {"messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(summary["assistant_steps"], 0)
        self.assertIn("no assistant messages",
                      traj_tokens.format_report("fake.json", summary))

    def test_bad_shapes_are_errors(self):
        with self.assertRaises(ValueError):
            traj_tokens.summarize({"nope": []})
        with self.assertRaises(ValueError):
            traj_tokens.summarize({"messages": [assistant(-1, 5)]})
        half = {"messages": [{"role": "assistant", "extra": {
            "response": {"usage": {"prompt_tokens": 5}}}}]}
        with self.assertRaises(ValueError):
            traj_tokens.summarize(half)


class MainTest(unittest.TestCase):
    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "traj.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(WITH_USAGE, handle)
            self.assertEqual(traj_tokens.main([path]), 0)
            self.assertEqual(traj_tokens.main(["--json", path]), 0)
            self.assertEqual(
                traj_tokens.main([os.path.join(tmp, "nope.json")]), 2)


if __name__ == "__main__":
    unittest.main()
