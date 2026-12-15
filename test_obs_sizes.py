#!/usr/bin/env python3
"""Offline tests for obs_sizes.py, using the queue 7 fixtures."""

import contextlib
import io
import json
import unittest
from pathlib import Path

import obs_sizes

FIXTURES = (Path(__file__).resolve().parent
            / "../../night-queue7/out/fixtures")


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def trajectory(observations, usages=None):
    """Synthetic trajectory: prompt, then assistant/observation."""
    messages = [{"role": "system", "content": "sys"},
                {"role": "user", "content": "the task"}]
    usages = usages or [None] * (len(observations) + 1)
    for index, text in enumerate(observations):
        message = {"role": "assistant", "content": "cmd"}
        if usages[index]:
            message["extra"] = {"response": {"usage": usages[index]}}
        messages.append(message)
        messages.append({"role": "user", "content": text})
    last = {"role": "assistant", "content": "done"}
    if usages[len(observations)]:
        last["extra"] = {"response": {
            "usage": usages[len(observations)]}}
    messages.append(last)
    return {"messages": messages}


@unittest.skipUnless(FIXTURES.is_dir(), "queue 7 fixtures missing")
class FixtureTests(unittest.TestCase):
    def test_clean_pass_small_observations(self):
        result = obs_sizes.analyze(
            load_fixture("fixture-clean-pass.json"))
        self.assertEqual(len(result["observations"]), 2)
        self.assertEqual(result["over_threshold"], [])
        self.assertEqual(
            sum(b["count"] for b in result["histogram"]), 2)
        self.assertIsNotNone(result["chars_per_token"])

    def test_overflow_fixture_flags_elided_steps(self):
        result = obs_sizes.analyze(
            load_fixture("fixture-context-overflow.json"),
            threshold=10000)
        self.assertEqual(len(result["observations"]), 2)
        self.assertEqual(
            [o["elided_chars"] for o in result["observations"]],
            [48213, 913377])
        self.assertEqual(len(result["over_threshold"]), 2)
        # Shown chars stay small; total carries the elided bulk.
        for obs in result["observations"]:
            self.assertLess(obs["shown_chars"], 1000)
            self.assertGreater(obs["total_chars"], 10000)
        top = result["histogram"][-1]
        self.assertEqual(top, {"bucket": "100000+", "count": 1})

    def test_git_commit_fixture(self):
        result = obs_sizes.analyze(
            load_fixture("fixture-git-commit-empty-diff.json"))
        self.assertEqual(len(result["observations"]), 2)
        self.assertEqual(result["assistant_steps"], 3)


class AnalyzeTests(unittest.TestCase):
    def test_first_user_message_is_not_an_observation(self):
        result = obs_sizes.analyze(trajectory(["x" * 50]))
        self.assertEqual(len(result["observations"]), 1)
        self.assertEqual(result["observations"][0]["shown_chars"], 50)
        self.assertEqual(result["observations"][0]["step"], 1)

    def test_histogram_buckets_and_threshold(self):
        sizes = [10, 500, 5000, 50000, 500000]
        result = obs_sizes.analyze(
            trajectory(["x" * n for n in sizes]), threshold=10000)
        counts = [b["count"] for b in result["histogram"]]
        self.assertEqual(counts, [1, 1, 1, 1, 1])
        self.assertEqual(
            [o["step"] for o in result["over_threshold"]], [4, 5])

    def test_threshold_is_strictly_over(self):
        result = obs_sizes.analyze(trajectory(["x" * 100]),
                                   threshold=100)
        self.assertEqual(result["over_threshold"], [])

    def test_chars_per_token_from_usage_delta(self):
        # Prompt grows 1200 -> 1450, previous completion 180, so
        # the observation is about 70 tokens for 280 shown chars.
        usages = [
            {"prompt_tokens": 1200, "completion_tokens": 180},
            {"prompt_tokens": 1450, "completion_tokens": 90},
        ]
        result = obs_sizes.analyze(trajectory(["x" * 280], usages))
        estimate = result["chars_per_token"]
        self.assertAlmostEqual(estimate["chars_per_token"], 4.0)
        self.assertEqual(estimate["steps_used"], 1)

    def test_no_usage_no_estimate(self):
        result = obs_sizes.analyze(trajectory(["hello"]))
        self.assertIsNone(result["chars_per_token"])

    def test_negative_delta_skipped_not_averaged(self):
        usages = [
            {"prompt_tokens": 2000, "completion_tokens": 500},
            {"prompt_tokens": 2100, "completion_tokens": 10},
        ]
        result = obs_sizes.analyze(trajectory(["x" * 100], usages))
        self.assertIsNone(result["chars_per_token"])

    def test_bare_list_and_list_content(self):
        data = [{"role": "user", "content": "task"},
                {"role": "assistant", "content": "cmd"},
                {"role": "user",
                 "content": [{"type": "text", "text": "abc"},
                             {"type": "text", "text": "de"}]}]
        result = obs_sizes.analyze(data)
        self.assertEqual(result["observations"][0]["shown_chars"], 5)

    def test_bad_shape_raises(self):
        with self.assertRaises(ValueError):
            obs_sizes.analyze({"nope": []})


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = obs_sizes.main(argv)
        return code, out.getvalue(), err.getvalue()

    @unittest.skipUnless(FIXTURES.is_dir(), "fixtures missing")
    def test_main_over_fixture_dir_and_json(self):
        code, out, _ = self.run_main([str(FIXTURES)])
        self.assertEqual(code, 0)
        self.assertIn("3 trajectories", out)
        self.assertIn("over threshold 10000", out)
        code, out, _ = self.run_main(
            [str(FIXTURES / "fixture-clean-pass.json"), "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertEqual(len(parsed[0]["observations"]), 2)

    def test_main_missing_file_exit_2(self):
        code, _, err = self.run_main(["/nonexistent/x.json"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
