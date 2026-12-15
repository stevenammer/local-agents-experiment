"""Tests for step_trace.py. All trajectories here are invented."""

import json
import tempfile
import unittest
from pathlib import Path

import step_trace as st


def trajectory(observations, prompt="do the task"):
    messages = [{"role": "system", "content": "you are an agent"},
                {"role": "user", "content": prompt}]
    for text in observations:
        messages.append({"role": "assistant",
                         "content": "trying something"})
        messages.append({"role": "user", "content": text})
    return {"info": {"exit_status": "Submitted"},
            "messages": messages}


class TraceTests(unittest.TestCase):
    def test_per_step_estimates_and_cumulative(self):
        # Prompt is 11 chars, so 3 estimated tokens overhead.
        # Observations of 400 chars are 100 tokens each at 4
        # chars per token.
        data = trajectory(["x" * 400, "y" * 400, "z" * 400])
        result = st.trace(data, window_tokens=1000)
        self.assertEqual(result["prompt_chars"], 11)
        self.assertEqual(result["prompt_estimated_tokens"], 3)
        self.assertEqual(
            [r["estimated_tokens"] for r in result["rows"]],
            [100, 100, 100])
        self.assertEqual(
            [r["cumulative_estimated_tokens"]
             for r in result["rows"]],
            [103, 203, 303])
        self.assertIsNone(result["crossing_step"])

    def test_crossing_step(self):
        data = trajectory(["x" * 400] * 5)
        result = st.trace(data, window_tokens=250)
        # Cumulative: 103, 203, 303, so step 3 crosses 250.
        self.assertEqual(result["crossing_step"], 3)
        self.assertEqual(result["steps_fit"], 2)
        report = st.format_report(result)
        self.assertIn("crosses window", report)
        self.assertIn("estimates", report)

    def test_prompt_alone_over_window(self):
        data = trajectory(["x" * 40], prompt="p" * 4000)
        result = st.trace(data, window_tokens=100)
        self.assertEqual(result["crossing_step"], 0)

    def test_include_first_user(self):
        data = trajectory(["x" * 400], prompt="p" * 400)
        result = st.trace(data, window_tokens=1000,
                          include_first_user=True)
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["prompt_chars"], 0)

    def test_tool_role_and_list_content(self):
        data = {"messages": [
            {"role": "user", "content": "task"},
            {"role": "assistant", "content": "call"},
            {"role": "tool",
             "content": [{"type": "text", "text": "a" * 200},
                         {"type": "text", "text": "b" * 200}]},
        ]}
        result = st.trace(data, window_tokens=1000)
        self.assertEqual(result["rows"][0]["chars"], 400)
        self.assertEqual(result["rows"][0]["estimated_tokens"],
                         100)

    def test_top_level_list_and_alternate_keys(self):
        messages = trajectory(["x" * 400])["messages"]
        self.assertEqual(
            len(st.trace(messages, 1000)["rows"]), 1)
        self.assertEqual(
            len(st.trace({"history": messages}, 1000)["rows"]), 1)

    def test_unknown_shape_raises(self):
        with self.assertRaises(ValueError):
            st.trace({"something": "else"}, 1000)

    def test_per_step_overhead_counts(self):
        data = trajectory(["x" * 400, "y" * 400])
        result = st.trace(data, window_tokens=1000,
                          per_step_overhead_tokens=50)
        self.assertEqual(
            [r["estimated_tokens"] for r in result["rows"]],
            [150, 150])

    def test_main_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "traj.json"
            path.write_text(json.dumps(trajectory(["x" * 400])),
                            encoding="utf-8")
            self.assertEqual(
                st.main([str(path), "--window-tokens", "1000"]),
                0)
            self.assertEqual(
                st.main([str(path) + ".nope",
                         "--window-tokens", "1000"]), 2)


if __name__ == "__main__":
    unittest.main()
