#!/usr/bin/env python3
"""Tests for obs_size_trend. Synthetic fixtures only.

V1 ran on real trajectories (doc 42), but no real file was
opened for these tests, and the receipt shape below is
invented. Nothing here claims a real file shape beyond
what doc 41 and the
overflow_by_step header state: messages list, assistant
messages carry extra.actions, info.exit_status holds the
exit string, and non-assistant messages are observations.
Every other shape tested here is a defensive fallback,
labeled as such in the tool's docstring.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import obs_size_trend as trend


def assistant(text="ok", actions=None):
    message = {"role": "assistant", "content": text}
    if actions is not None:
        message["extra"] = {"actions": actions}
    return message


def tool(text):
    return {"role": "tool", "content": text}


def trajectory(messages, exit_status="Submitted"):
    return {"messages": messages,
            "info": {"exit_status": exit_status}}


def overflow_trajectory(messages,
                        exit_status="ContextWindowExceededError"):
    return trajectory(messages, exit_status)


class MeanMaxStepTests(unittest.TestCase):
    def test_mean_max_and_biggest_step(self):
        data = overflow_trajectory([
            {"role": "system", "content": "sys!"},        # 4
            {"role": "user", "content": "task text here"},  # 14
            assistant("thinking", actions=[{"command": "ls"}]),
            tool("x" * 100),
            assistant("more", actions=[{"command": "cat f"}]),
            tool("y" * 50),
            assistant("again", actions=[{"command": "pwd"}]),
            tool("z" * 10),
        ])
        result = trend.analyze(data)
        self.assertTrue(result["overflow"])
        self.assertEqual(result["assistant_steps"], 3)
        self.assertEqual(result["observations"], 5)
        self.assertEqual(result["observation_chars"],
                         4 + 14 + 100 + 50 + 10)
        self.assertAlmostEqual(result["mean_obs_chars"],
                               178 / 5)
        self.assertEqual(result["max_obs_chars"], 100)
        # The 100-char observation came back after step 1.
        self.assertEqual(result["biggest_obs_step"], 1)
        self.assertEqual(result["biggest_ties"], 1)
        self.assertTrue(result["counts_consistent"])
        line = trend.format_line("run1", 1, result)
        self.assertIn("mean_obs_chars=35.6", line)
        self.assertIn("max_obs_chars=100", line)
        self.assertIn("biggest_obs_step=1", line)

    def test_opening_prompt_biggest_is_step_zero(self):
        data = trajectory([
            {"role": "user", "content": "p" * 80},
            assistant(actions=[]),
            tool("small"),
            assistant(actions=[]),
            tool("tiny"),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["max_obs_chars"], 80)
        self.assertEqual(result["biggest_obs_step"], 0)

    def test_trailing_observation_step_is_total_steps(self):
        # The observation that filled the window sits after
        # the last assistant message, so its step is the
        # total assistant count, matching overflow_by_step.
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("a" * 30),
            assistant(actions=[]),
            tool("b" * 90),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["max_obs_chars"], 90)
        self.assertEqual(result["biggest_obs_step"], 2)
        self.assertEqual(result["assistant_steps"], 2)

    def test_tie_earliest_step_wins_and_ties_counted(self):
        data = trajectory([
            {"role": "user", "content": "hi"},   # 2, step 0
            assistant(actions=[]),
            tool("x" * 40),                      # step 1
            assistant(actions=[]),
            tool("y" * 40),                      # step 2
            assistant(actions=[]),
            tool("z" * 40),                      # step 3
        ])
        result = trend.analyze(data)
        self.assertEqual(result["max_obs_chars"], 40)
        self.assertEqual(result["biggest_obs_step"], 1)
        self.assertEqual(result["biggest_ties"], 3)

    def test_mean_rounding_one_decimal(self):
        # 10 chars over 3 observations is 3.333..., printed
        # as 3.3, with the exact total and count alongside.
        data = trajectory([
            assistant(actions=[]),
            tool("aaaa"), tool("bbb"), tool("ccc"),
        ])
        result = trend.analyze(data)
        line = trend.format_line("t", 1, result)
        self.assertIn("observation_chars=10", line)
        self.assertIn("observations=3", line)
        self.assertIn("mean_obs_chars=3.3", line)
        # 5 over 3 rounds up to 1.7.
        data = trajectory([
            assistant(actions=[]),
            tool("aa"), tool("bb"), tool("c"),
        ])
        line = trend.format_line("t", 1, trend.analyze(data))
        self.assertIn("mean_obs_chars=1.7", line)

    def test_assistant_content_and_commands_never_counted(self):
        data = overflow_trajectory([
            assistant("a" * 999,
                      actions=[{"command": "b" * 999}]),
            tool("c" * 7),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["observation_chars"], 7)
        self.assertEqual(result["mean_obs_chars"], 7.0)
        self.assertEqual(result["max_obs_chars"], 7)

    def test_no_overflow_run(self):
        data = trajectory([
            {"role": "user", "content": "hello"},  # 5
            assistant(actions=[]),
            tool("done!"),                          # 5
        ], exit_status="Submitted")
        result = trend.analyze(data)
        self.assertFalse(result["overflow"])
        line = trend.format_line("run1", 1, result)
        self.assertIn("overflow=no", line)
        self.assertIn("mean_obs_chars=5.0", line)
        self.assertIn("biggest_ties=2", line)


class EmptyAndMalformedTests(unittest.TestCase):
    def test_zero_observations_none_not_zero(self):
        result = trend.analyze(
            overflow_trajectory([assistant(actions=[])]))
        self.assertEqual(result["observations"], 0)
        self.assertIsNone(result["mean_obs_chars"])
        self.assertIsNone(result["max_obs_chars"])
        self.assertIsNone(result["biggest_obs_step"])
        self.assertEqual(result["biggest_ties"], 0)
        self.assertTrue(result["counts_consistent"])
        line = trend.format_line("empty", 1, result)
        self.assertIn("mean_obs_chars=none", line)
        self.assertIn("max_obs_chars=none", line)
        self.assertIn("biggest_obs_step=none", line)

    def test_empty_messages(self):
        result = trend.analyze(trajectory([]))
        self.assertEqual(result["messages"], 0)
        self.assertEqual(result["observations"], 0)
        self.assertTrue(result["counts_consistent"])

    def test_no_messages_list_raises(self):
        for data in ({"info": {}}, {"messages": "nope"},
                     42, "text", None, True):
            with self.subTest(data=repr(data)):
                with self.assertRaises(ValueError):
                    trend.analyze(data)

    def test_non_dict_messages_counted_not_fatal(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            "junk entry",
            17,
            None,
            tool("abcd"),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["malformed_messages"], 3)
        self.assertEqual(result["observation_chars"], 4)
        self.assertEqual(result["max_obs_chars"], 4)
        self.assertTrue(result["counts_consistent"])

    def test_non_string_exit_status(self):
        data = {"messages": [assistant(), tool("hi")],
                "info": {"exit_status": 137}}
        result = trend.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertTrue(result["exit_status_found"])
        self.assertFalse(result["exit_status_is_string"])

    def test_missing_info_and_top_level_list_fallbacks(self):
        result = trend.analyze(
            {"messages": [assistant(), tool("hi")]})
        self.assertFalse(result["overflow"])
        self.assertFalse(result["exit_status_found"])
        self.assertEqual(result["observation_chars"], 2)
        result = trend.analyze([assistant(), tool("abcd")])
        self.assertFalse(result["overflow"])
        self.assertEqual(result["observation_chars"], 4)

    def test_odd_content_counts_zero_and_tallies(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": 12345},
            {"role": "tool"},
            {"role": "tool", "content": None},
            {"role": "tool", "content": {"unexpected": "shape"}},
            tool("real"),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["observation_chars"], 4)
        self.assertEqual(result["observations"], 5)
        self.assertEqual(result["content_other"], 1)
        self.assertEqual(result["content_missing"], 2)
        self.assertEqual(result["content_dict"], 1)
        self.assertEqual(result["malformed_content"], 2)
        self.assertEqual(result["max_obs_chars"], 4)
        self.assertAlmostEqual(result["mean_obs_chars"], 4 / 5)


class ContentShapeTests(unittest.TestCase):
    """Same length definition as overflow_by_step, on purpose."""

    def test_content_list_of_strings(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "user", "content": ["abc", "de", "f"]},
        ])
        result = trend.analyze(data)
        self.assertEqual(result["observation_chars"], 6)
        self.assertEqual(result["max_obs_chars"], 6)
        self.assertEqual(result["content_list"], 1)

    def test_content_list_of_dict_parts(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": [
                {"type": "text", "text": "abcd"},
                {"type": "text", "content": "efg"},
                {"type": "image", "source": "ignored"},
                "hi",
                42,
                None,
            ]},
        ])
        result = trend.analyze(data)
        # 4 + 3 + 0 + 2, with the image part and the number
        # tallied as malformed, the null part as empty.
        self.assertEqual(result["observation_chars"], 9)
        self.assertEqual(result["malformed_content"], 2)

    def test_nested_content_list(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": [
                {"content": [{"text": "abc"}, "de"]},
            ]},
        ])
        self.assertEqual(
            trend.analyze(data)["observation_chars"], 5)

    def test_dict_content_directly(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": {"text": "abcdef"}},
        ])
        result = trend.analyze(data)
        self.assertEqual(result["observation_chars"], 6)
        self.assertEqual(result["content_dict"], 1)

    def test_text_wins_over_content_in_one_part(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": [
                {"text": "abc", "content": "abcdefghij"}]},
        ])
        self.assertEqual(
            trend.analyze(data)["observation_chars"], 3)

    def test_unicode_counts_code_points_not_bytes(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("héllo"),  # 5 code points, 6 UTF-8 bytes
        ])
        result = trend.analyze(data)
        self.assertEqual(result["observation_chars"], 5)
        self.assertEqual(result["max_obs_chars"], 5)


class CutoffTests(unittest.TestCase):
    def test_post_overflow_messages_excluded(self):
        data = overflow_trajectory([
            {"role": "user", "content": "task"},       # 4
            assistant(actions=[]),
            tool("x" * 40),
            assistant(actions=[]),
            tool("y" * 10),
            {"role": "error",
             "content": "ContextWindowExceededError"},
            assistant(actions=[]),
            tool("z" * 9999),
        ])
        result = trend.analyze(data)
        self.assertTrue(result["overflow"])
        self.assertEqual(result["observation_chars"], 4 + 40 + 10)
        self.assertEqual(result["max_obs_chars"], 40)
        self.assertEqual(result["biggest_obs_step"], 1)
        self.assertEqual(result["cutoff_reason"],
                         "overflow_marker")
        self.assertTrue(result["overflow_marker_found"])
        self.assertEqual(result["messages_after_cutoff"], 3)
        self.assertTrue(result["counts_consistent"])

    def test_tool_output_mentioning_error_is_not_a_marker(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("grep found ContextWindowExceededError here"),
            assistant(actions=[]),
            tool("later output"),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["cutoff_reason"],
                         "end_of_messages")
        self.assertEqual(result["messages_after_cutoff"], 0)
        self.assertEqual(result["observations"], 2)

    def test_marker_ignored_when_run_did_not_overflow(self):
        data = trajectory([
            assistant(actions=[]),
            {"role": "error",
             "content": "ContextWindowExceededError"},
            tool("after"),
        ], exit_status="Submitted")
        result = trend.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertEqual(result["messages_after_cutoff"], 0)
        self.assertEqual(result["observations"], 2)


class AssistantDetectionTests(unittest.TestCase):
    def test_extra_actions_without_role_counts_as_step(self):
        data = overflow_trajectory([
            {"content": "no role here",
             "extra": {"actions": [{"command": "ls"}]}},
            tool("x" * 20),
            {"role": "Assistant", "content": "caps role"},
            tool("y" * 5),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["assistant_steps"], 2)
        self.assertEqual(result["assistant_by_role"], 1)
        self.assertEqual(result["assistant_by_extra_only"], 1)
        self.assertEqual(result["max_obs_chars"], 20)
        self.assertEqual(result["biggest_obs_step"], 1)

    def test_explicit_tool_role_wins_over_extra_actions(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": "output",
             "extra": {"actions": [{"command": "ls"}]}},
        ])
        result = trend.analyze(data)
        self.assertEqual(result["assistant_steps"], 1)
        self.assertEqual(result["observation_chars"],
                         len("output"))
        self.assertEqual(result["assistant_by_extra_only"], 0)


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = trend.main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def write(self, directory, name, data):
        path = Path(directory) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def task_with_obs(self, lengths):
        messages = [{"role": "user", "content": "task"}]
        for length in lengths:
            messages.append(assistant(actions=[]))
            messages.append(tool("x" * length))
        return overflow_trajectory(messages)

    def test_single_file_and_self_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "task_a.traj.json",
                              overflow_trajectory([
                                  {"role": "user",
                                   "content": "secret task text"},
                                  assistant(actions=[]),
                                  tool("secret output " * 10),
                              ]))
            status, out, err = self.run_cli(
                ["--self-check", str(path)])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("task_a.traj: run=1 "))
        self.assertIn("overflow=yes", lines[0])
        self.assertIn("max_obs_chars=140", lines[0])
        self.assertIn("biggest_obs_step=1", lines[0])
        self.assertTrue(
            lines[1].startswith("task_a.traj self-check: "))
        self.assertIn("messages=3", lines[1])
        self.assertIn("counts_consistent=yes", lines[1])
        self.assertNotIn("secret", out)
        self.assertNotIn(tmp, out)

    def test_no_self_check_line_without_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "task_a.json",
                              self.task_with_obs([10, 20]))
            status, out, err = self.run_cli([str(path)])
        self.assertEqual(status, 0)
        self.assertNotIn("self-check", out)
        # One task seen once, so no trend line either.
        self.assertNotIn("trend:", out)

    def test_multiple_runs_trend_in_argument_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Run dirs passed oldest first. Same stem in
            # each is the same task in a different run.
            self.write(tmp, "alpha_dir/task_a.json",
                       self.task_with_obs([10, 10]))
            self.write(tmp, "alpha_dir/task_b.json",
                       self.task_with_obs([5]))
            self.write(tmp, "beta_dir/task_a.json",
                       self.task_with_obs([30, 50]))
            self.write(tmp, "beta_dir/task_b.json",
                       self.task_with_obs([5]))
            self.write(tmp, "gamma_dir/task_a.json",
                       self.task_with_obs([90]))
            status, out, err = self.run_cli([
                str(Path(tmp) / "alpha_dir"),
                str(Path(tmp) / "beta_dir"),
                str(Path(tmp) / "gamma_dir")])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        # Labels are stems with a dedup suffix, no dir names.
        self.assertIn("task_a: run=1 ", out)
        self.assertIn("task_a#2: run=2 ", out)
        self.assertIn("task_a#3: run=3 ", out)
        self.assertNotIn("alpha_dir", out)
        self.assertNotIn("beta_dir", out)
        self.assertNotIn("gamma_dir", out)
        # task_a observations: run 1 has 4, 10, 10 (mean
        # 8.0, max 10 at step 1, tied); run 2 has 4, 30,
        # 50 (mean 28.0, max 50 at step 2); run 3 has 4,
        # 90 (mean 47.0, max 90 at step 1).
        self.assertIn(
            "task_a trend: runs=3 "
            "mean_obs_chars=8.0,28.0,47.0 "
            "max_obs_chars=10,50,90 "
            "biggest_obs_step=1,2,1 "
            "mean_delta_first_to_last=+39.0", out)
        # task_b is flat across its two runs.
        self.assertIn(
            "task_b trend: runs=2 "
            "mean_obs_chars=4.5,4.5 "
            "max_obs_chars=5,5 "
            "biggest_obs_step=1,1 "
            "mean_delta_first_to_last=+0.0", out)

    def test_trend_with_zero_observation_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "one/task_a.json",
                       trajectory([assistant(actions=[])]))
            self.write(tmp, "two/task_a.json",
                       self.task_with_obs([20]))
            status, out, err = self.run_cli([
                str(Path(tmp) / "one"),
                str(Path(tmp) / "two")])
        # Zero observations fails closed but doesn't stop
        # the good run or the trend line.
        self.assertEqual(status, 2)
        self.assertIn("error: task_a: no observations found",
                      err)
        self.assertIn("mean_obs_chars=none", out)
        self.assertIn(
            "task_a trend: runs=2 mean_obs_chars=none,12.0",
            out)
        self.assertIn("mean_delta_first_to_last=none", out)

    def test_directory_recursive_sorted_json_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "b_task.json",
                       self.task_with_obs([3]))
            self.write(tmp, "nested/a_task.json",
                       self.task_with_obs([3]))
            self.write(tmp, "notes.txt", "not json, not read")
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        labels = [line.split(":")[0]
                  for line in out.strip().splitlines()]
        self.assertEqual(labels, ["b_task", "a_task"])

    def test_bad_inputs_do_not_stop_good_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = self.write(tmp, "good.json",
                              self.task_with_obs([4]))
            bad_json = self.write(tmp, "bad.json", "{not json")
            no_messages = self.write(tmp, "empty.json",
                                     {"info": {}})
            missing = Path(tmp) / "missing.json"
            status, out, err = self.run_cli(
                [str(bad_json), str(good), str(no_messages),
                 str(missing)])
        # Still 2, but now only because of the invalid JSON
        # and the missing path. The no-messages file is
        # skipped quietly in v2 and counted once, with no
        # per-file error line.
        self.assertEqual(status, 2)
        self.assertIn("good: run=2 ", out)
        self.assertIn("error: bad: invalid JSON", err)
        self.assertNotIn("can't find a messages list", err)
        self.assertIn("skipped_non_trajectory_json=1", out)
        self.assertIn(
            "error: missing: not a file or directory", err)
        self.assertNotIn(tmp, err)
        self.assertNotIn(tmp, out)

    def test_empty_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertIn("no .json files in directory", err)

    def test_missing_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, out, err = self.run_cli(
                [str(Path(tmp) / "no_such_run")])
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertIn(
            "error: no_such_run: not a file or directory", err)
        self.assertNotIn(tmp, err)

    def test_no_content_or_exit_string_printed(self):
        sentinel = "SENTINEL-do-not-print-this"
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "one/task_a.json",
                       overflow_trajectory(
                           [{"role": "user",
                             "content": sentinel},
                            assistant(
                                sentinel,
                                actions=[{"command": sentinel}]),
                            tool(sentinel * 3)],
                           exit_status=(
                               "ContextWindowExceededError "
                               + sentinel)))
            self.write(tmp, "two/task_a.json",
                       overflow_trajectory(
                           [{"role": "user",
                             "content": sentinel},
                            assistant(actions=[]),
                            tool(sentinel)]))
            status, out, err = self.run_cli([
                "--self-check",
                str(Path(tmp) / "one"),
                str(Path(tmp) / "two")])
        self.assertEqual(status, 0)
        self.assertIn("self-check", out)
        self.assertIn("task_a trend:", out)
        self.assertNotIn(sentinel, out)
        self.assertNotIn(sentinel, err)
        self.assertNotIn("ContextWindowExceededError", out)
        self.assertNotIn("ContextWindowExceededError", err)


class V2SkipAndHistogramTests(unittest.TestCase):
    """Queue 18: quiet skip of non-trajectory JSON, buckets."""

    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = trend.main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def write(self, directory, name, data):
        path = Path(directory) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def task_with_obs(self, lengths):
        messages = [{"role": "user", "content": "task"}]
        for length in lengths:
            messages.append(assistant(actions=[]))
            messages.append(tool("x" * length))
        return overflow_trajectory(messages)

    def test_receipt_in_run_dir_skipped_quietly(self):
        # The doc 42 case: a directory that also holds a
        # canary-receipt.json. Invented receipt shape.
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "task_a.json",
                       self.task_with_obs([10, 20]))
            self.write(tmp, "canary-receipt.json",
                       {"canary": "ok", "tasks": 6})
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertIn("task_a: run=1 ", out)
        self.assertNotIn("canary-receipt", out)
        lines = out.strip().splitlines()
        self.assertEqual(lines[-1],
                         "skipped_non_trajectory_json=1")
        # One summary line total, not one per skipped file.
        self.assertEqual(out.count("skipped_non_trajectory"), 1)

    def test_many_skips_still_one_summary_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "task_a.json",
                       self.task_with_obs([10]))
            self.write(tmp, "canary-receipt.json", {"a": 1})
            self.write(tmp, "score.json", {"vault_pass": 2})
            self.write(tmp, "scalar.json", 42)
            self.write(tmp, "text.json", '"just a string"')
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertIn("skipped_non_trajectory_json=4", out)
        self.assertEqual(out.count("skipped_non_trajectory"), 1)

    def test_no_summary_line_when_nothing_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "task_a.json",
                              self.task_with_obs([10]))
            status, out, err = self.run_cli([str(path)])
        self.assertEqual(status, 0)
        self.assertNotIn("skipped", out)
        self.assertNotIn("skipped", err)

    def test_all_inputs_skipped_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "canary-receipt.json", {"a": 1})
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 2)
        self.assertIn("skipped_non_trajectory_json=1", out)
        self.assertIn("no trajectory files read", err)

    def test_single_non_trajectory_file_argument_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt = self.write(tmp, "canary-receipt.json",
                                 {"a": 1})
            good = self.write(tmp, "task_a.json",
                              self.task_with_obs([10]))
            status, out, err = self.run_cli(
                [str(receipt), str(good)])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertIn("task_a: run=2 ", out)
        self.assertIn("skipped_non_trajectory_json=1", out)

    def test_invalid_json_is_not_counted_as_skipped(self):
        # Corrupt JSON stays a loud error; only valid JSON
        # with the wrong shape gets the quiet skip.
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "task_a.json",
                       self.task_with_obs([10]))
            self.write(tmp, "broken.json", "{not json")
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 2)
        self.assertIn("error: broken: invalid JSON", err)
        self.assertNotIn("skipped_non_trajectory", out)

    def test_zero_observation_trajectory_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "task_a.json",
                       trajectory([assistant(actions=[])]))
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 2)
        self.assertIn("no observations found", err)
        self.assertNotIn("skipped_non_trajectory", out)

    def test_skipped_file_does_not_join_trend(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "one/task_a.json",
                       self.task_with_obs([10]))
            # Same stem, but not a trajectory: no trend line
            # may be built from it.
            self.write(tmp, "two/task_a.json", {"receipt": 1})
            status, out, err = self.run_cli([
                str(Path(tmp) / "one"),
                str(Path(tmp) / "two")])
        self.assertEqual(status, 0)
        self.assertNotIn("trend:", out)
        self.assertIn("skipped_non_trajectory_json=1", out)

    def test_histogram_bucket_boundaries(self):
        # Lower bound inclusive, upper exclusive: exactly
        # 500 lands in 500-2000, exactly 10000 in 10000+.
        lengths = [0, 499, 500, 1999, 2000, 4999, 5000,
                   9999, 10000, 12000]
        messages = [assistant(actions=[])]
        for length in lengths:
            messages.append(tool("x" * length))
        result = trend.analyze(overflow_trajectory(messages))
        self.assertEqual(result["histogram"], (2, 2, 2, 2, 2))
        self.assertEqual(sum(result["histogram"]),
                         result["observations"])
        self.assertTrue(result["counts_consistent"])
        line = trend.format_histogram("t", result)
        self.assertEqual(
            line,
            "t histogram: 0-500=2 500-2000=2 2000-5000=2 "
            "5000-10000=2 10000+=2")

    def test_histogram_cli_line_and_default_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Observations: opening prompt 4, then 600,
            # 3000, 12000. One per bucket except 5000-10000.
            path = self.write(
                tmp, "task_a.json",
                self.task_with_obs([600, 3000, 12000]))
            status, out, err = self.run_cli([str(path)])
            self.assertEqual(status, 0)
            self.assertNotIn("histogram", out)
            status, out, err = self.run_cli(
                ["--histogram", "--self-check", str(path)])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("task_a: run=1 "))
        self.assertEqual(
            lines[1],
            "task_a histogram: 0-500=1 500-2000=1 "
            "2000-5000=1 5000-10000=0 10000+=1")
        self.assertTrue(
            lines[2].startswith("task_a self-check: "))
        self.assertIn("counts_consistent=yes", lines[2])

    def test_histogram_zero_observations_all_zero_buckets(self):
        result = trend.analyze(
            trajectory([assistant(actions=[])]))
        self.assertEqual(result["histogram"], (0, 0, 0, 0, 0))
        self.assertTrue(result["counts_consistent"])
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(
                tmp, "task_a.json",
                trajectory([assistant(actions=[])]))
            status, out, err = self.run_cli(
                ["--histogram", str(path)])
        self.assertEqual(status, 2)
        self.assertIn(
            "task_a histogram: 0-500=0 500-2000=0 "
            "2000-5000=0 5000-10000=0 10000+=0", out)

    def test_histogram_counts_only_before_cutoff(self):
        # Post-overflow marker observations stay excluded,
        # same cutoff as the mean and max.
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("x" * 600),
            {"role": "error",
             "content": "ContextWindowExceededError"},
            tool("y" * 12000),
        ])
        result = trend.analyze(data)
        self.assertEqual(result["histogram"], (0, 1, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
