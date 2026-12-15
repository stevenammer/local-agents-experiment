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



class TestQueue12Shapes(unittest.TestCase):
    """Sanitized shapes from doc 36 plus the queue 12 review.

    Real trajectories are NOT OPENED. Shapes only: clean submit
    (the empty-patch runs still submit cleanly, so this probe
    says submitted and patch_apply_check says the patch is
    empty), wrong patch (still a submit here), and no-submit
    timeout.
    """

    def test_no_submit_timeout_shape_exit_1(self):
        data = traj([("ls", "files"), ("cat a.py", "code"),
                     ("python -m pytest", "1 failed")],
                    exit_status="Timeout")
        result = tool.probe(data)
        self.assertFalse(result["submitted"])
        self.assertIsNone(result["submit_step"])
        self.assertEqual(result["window_steps"], [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text(json.dumps(data))
            self.assertEqual(tool.main([str(path)]), 1)

    def test_clean_submit_shape(self):
        # The submit itself is clean; whether the patch is empty
        # is patch_apply_check's call, not this probe's.
        data = traj([("ls", "files"),
                     (f"echo {SENTINEL}", SENTINEL + "\n")],
                    exit_status="Submitted")
        result = tool.probe(data)
        self.assertTrue(result["submitted"])
        self.assertEqual(result["submit_step"], 2)
        self.assertFalse(result["test_in_last_5"])

    def test_not_submitted_status_is_not_a_submit(self):
        for status in ("NotSubmittedError",
                       "Timeout after submit attempt",
                       "LimitsExceeded"):
            result = tool.probe(traj([("ls", "out")],
                                     exit_status=status))
            self.assertFalse(result["submitted"], status)

    def test_returncode_must_be_whole_number_zero(self):
        for rc in ("1", "0", 1.0, 0.0, True, False):
            obs = json.dumps({"output": SENTINEL,
                              "returncode": rc})
            result = tool.probe(traj([(f"echo {SENTINEL}", obs)]))
            self.assertFalse(result["submitted"], repr(rc))

    def test_sentinel_mention_in_command_is_not_submit(self):
        for command in (f"grep -r {SENTINEL} .",
                        f"cat > note.txt <<EOF\n{SENTINEL}\nEOF",
                        f"echo see {SENTINEL} in the docs"):
            result = tool.probe(traj([(command, None)]))
            self.assertFalse(result["submitted"], command)

    def test_echo_forms_of_the_sentinel_count(self):
        for command in (f"echo {SENTINEL}",
                        f'echo "{SENTINEL}"',
                        f"printf '%s\\n' {SENTINEL}",
                        f"ls; echo {SENTINEL}"):
            result = tool.probe(traj([(command, None)]))
            self.assertTrue(result["submitted"], command)
            self.assertEqual(result["source"], "sentinel_command")

    def test_mentioning_a_runner_is_not_a_test_run(self):
        for command in ("echo pytest", "cat pytest.ini",
                        "grep -r pytest .", "ls tests/"):
            data = traj([(command, "out"),
                         (f"echo {SENTINEL}", SENTINEL)])
            self.assertFalse(tool.probe(data)["test_in_last_5"],
                             command)

    def test_more_runner_forms_count(self):
        for command in ("make -C sub test", "./gradlew test",
                        "nox -s tests", "phpunit --testsuite unit",
                        "bun test", "deno test",
                        "cd x && pytest -q"):
            data = traj([(command, "out"),
                         (f"echo {SENTINEL}", SENTINEL)])
            self.assertTrue(tool.probe(data)["test_in_last_5"],
                            command)

    def test_exit_message_case_insensitive(self):
        data = traj([("ls", "out")])
        data["messages"].append({
            "role": "exit", "content": "",
            "extra": {"exit_status": "submitted"}})
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 1)
        self.assertEqual(result["source"], "exit_message")

    def test_non_object_message_is_bad_input(self):
        with self.assertRaises(ValueError):
            tool.probe({"messages": [42, None]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text('{"messages": [42]}')
            self.assertEqual(tool.main([str(path)]), 2)

    def test_disagreeing_message_lists_raise(self):
        with self.assertRaises(ValueError):
            tool.probe({
                "messages": [],
                "trajectory": traj([("ls", "out")])["messages"]})

    def test_empty_trajectory_no_submit(self):
        result = tool.probe({"messages": []})
        self.assertFalse(result["submitted"])
        self.assertEqual(result["total_steps"], 0)

    def test_command_newline_cannot_forge_report_lines(self):
        data = traj([("pytest\nFAKE submit step: 99", "ok"),
                     (f"echo {SENTINEL}", SENTINEL)])
        result = tool.probe(data)
        self.assertNotIn("\n", result["test_steps"][0]["command"])
        self.assertNotIn("\nFAKE", tool.format_report(result))

    def test_first_submit_wins(self):
        data = traj([(f"echo {SENTINEL}", SENTINEL),
                     ("ls", "out"),
                     (f"echo {SENTINEL}", SENTINEL)])
        result = tool.probe(data)
        self.assertEqual(result["submit_step"], 1)
        self.assertEqual(result["total_steps"], 3)

    def test_duplicate_json_keys_and_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text('{"messages": [], "messages": []}')
            self.assertEqual(tool.main([str(path)]), 2)
            data = traj([(f"echo {SENTINEL}", SENTINEL)])
            path.write_bytes(
                b"\xef\xbb\xbf" + json.dumps(data).encode())
            self.assertEqual(tool.main([str(path)]), 0)

if __name__ == "__main__":
    unittest.main()
