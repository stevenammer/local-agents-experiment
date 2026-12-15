"""Tests for submit_flow_probe.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import submit_flow_probe as tool

SENTINEL = tool.SENTINEL


def traj(steps, exit_status=None):
    """steps: [(command, observation), ...] after a prompt."""
    messages = [{"role": "system", "content": "sys"},
                {"role": "user", "content": "prompt"}]
    for command, observation in steps:
        messages.append({
            "role": "assistant", "content": "",
            "extra": {"actions": [{"command": command}]}})
        if observation is not None:
            messages.append({"role": "user",
                             "content": observation})
    data = {"messages": messages}
    if exit_status is not None:
        data["info"] = {"exit_status": exit_status}
    return data


class SubmitFlowProbeTests(unittest.TestCase):
    def test_sentinel_output_with_test_before(self):
        data = traj([
            ("ls", "files"),
            ("python -m pytest tests/", "1 passed"),
            (f"echo {SENTINEL}", SENTINEL + "\ndiff text"),
        ], exit_status="Submitted")
        result = tool.probe(data)
        self.assertTrue(result["submitted"])
        self.assertEqual(result["submit_step"], 3)
        self.assertEqual(result["steps_before"], 2)
        self.assertEqual(result["source"], "sentinel_output")
        self.assertTrue(result["test_in_last_5"])
        self.assertEqual(result["test_steps"][0]["step"], 2)

    def test_no_test_in_last_5(self):
        steps = [("python -m pytest", "ok")]
        steps += [(f"ls {i}", "out") for i in range(5)]
        steps.append((f"echo {SENTINEL}", SENTINEL))
        result = tool.probe(traj(steps))
        self.assertEqual(result["submit_step"], 7)
        self.assertFalse(result["test_in_last_5"])
        self.assertEqual(result["window_steps"], [2, 3, 4, 5, 6])

    def test_test_exactly_5_steps_before_counts(self):
        steps = [("pytest -q", "ok")]
        steps += [(f"ls {i}", "out") for i in range(4)]
        steps.append((f"echo {SENTINEL}", SENTINEL))
        result = tool.probe(traj(steps))
        self.assertEqual(result["submit_step"], 6)
        self.assertTrue(result["test_in_last_5"])

    def test_failed_submit_attempt_does_not_count(self):
        failed = json.dumps(
            {"output": SENTINEL + "\n", "returncode": 1})
        data = traj([
            (f"echo {SENTINEL} && false", failed),
            ("ls", "out"),
            (f"echo {SENTINEL}", SENTINEL),
        ])
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 3)

    def test_sentinel_not_first_line_is_not_submit(self):
        data = traj([("make", "building\n" + SENTINEL)])
        result = tool.probe(data)
        self.assertFalse(result["submitted"])

    def test_exit_message_pins_step(self):
        data = traj([("ls", "out"), ("cat x.py", "code")])
        data["messages"].append({
            "role": "exit", "content": "",
            "extra": {"exit_status": "Submitted",
                      "submission": ""}})
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 2)
        self.assertEqual(result["source"], "exit_message")

    def test_sentinel_command_fallback(self):
        data = traj([("ls", "out"),
                     (f"echo {SENTINEL} && cat patch.txt", None)])
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 2)
        self.assertEqual(result["source"], "sentinel_command")

    def test_info_only_submit(self):
        data = traj([("ls", "out"), ("pytest", "ok")],
                    exit_status="Submitted")
        result = tool.probe(data)
        self.assertTrue(result["submitted"])
        self.assertIsNone(result["submit_step"])
        self.assertEqual(result["source"], "info_only")
        self.assertEqual(result["steps_before"], 2)
        self.assertTrue(result["test_in_last_5"])

    def test_no_submit_exit_1(self):
        data = traj([("ls", "out")],
                    exit_status="ContextWindowExceededError")
        result = tool.probe(data)
        self.assertFalse(result["submitted"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text(json.dumps(data))
            self.assertEqual(tool.main([str(path)]), 1)

    def test_reading_test_file_is_not_a_test_run(self):
        data = traj([("cat test_foo.py", "code"),
                     (f"echo {SENTINEL}", SENTINEL)])
        self.assertFalse(tool.probe(data)["test_in_last_5"])

    def test_tool_calls_and_bash_block_variants(self):
        data = {"messages": [
            {"role": "user", "content": "prompt"},
            {"role": "assistant", "content": "",
             "tool_calls": [{"function": {"arguments":
                              json.dumps({"command": "pytest"})}}]},
            {"role": "user", "content": "ok"},
            {"role": "assistant",
             "content": f"```bash\necho {SENTINEL}\n```"},
            {"role": "user", "content": SENTINEL},
        ]}
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 2)
        self.assertTrue(result["test_in_last_5"])

    def test_bad_input_exit_2(self):
        self.assertEqual(tool.main(["/nope.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text('{"nope": 1}')
            self.assertEqual(tool.main([str(path)]), 2)

    def test_bare_list_and_history_key(self):
        messages = traj([(f"echo {SENTINEL}", SENTINEL)])["messages"]
        self.assertEqual(tool.probe(messages)["submit_step"], 1)
        self.assertEqual(
            tool.probe({"history": messages})["submit_step"], 1)


if __name__ == "__main__":
    unittest.main()
