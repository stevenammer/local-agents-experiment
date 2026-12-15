#!/usr/bin/env python3
"""Tests for overflow_by_step. Synthetic fixtures only.

No real trajectory was available locally, so nothing here
claims a real file shape beyond what doc 40 states:
messages list, assistant messages carry extra.actions,
info.exit_status holds the exit string. Every other shape
tested here is a defensive fallback, labeled as such in the
tool's docstring.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import overflow_by_step as obs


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


class OverflowFoundTests(unittest.TestCase):
    def test_overflow_step_and_observation_chars(self):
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
        result = obs.analyze(data)
        self.assertTrue(result["overflow"])
        self.assertEqual(result["overflow_step"], 3)
        self.assertEqual(result["next_attempted_step"], 4)
        self.assertEqual(result["assistant_steps_before_cutoff"], 3)
        self.assertEqual(result["observation_chars"],
                         4 + 14 + 100 + 50 + 10)
        self.assertEqual(result["observations"], 5)
        self.assertEqual(result["largest_observation_chars"],
                         [100, 50, 14, 10, 4])
        self.assertEqual(result["cutoff_reason"], "end_of_messages")
        self.assertTrue(result["counts_consistent"])

    def test_exit_string_with_detail_after_the_name(self):
        data = overflow_trajectory(
            [assistant()], exit_status=(
                "ContextWindowExceededError: prompt too long"))
        self.assertTrue(obs.analyze(data)["overflow"])

    def test_case_insensitive_and_separated_spellings(self):
        for exit_status in (
                "contextwindowexceedederror",
                "CONTEXTWINDOWEXCEEDEDERROR",
                "context_window_exceeded_error",
                "Context Window Exceeded Error",
                "exit: context-window-exceeded-error (retry)"):
            with self.subTest(exit_status=exit_status):
                data = overflow_trajectory([assistant()],
                                           exit_status)
                self.assertTrue(obs.analyze(data)["overflow"])

    def test_similar_but_different_exit_is_not_overflow(self):
        for exit_status in ("ContextWindowError",
                            "WindowExceededError",
                            "LimitsExceeded",
                            "Submitted",
                            ""):
            with self.subTest(exit_status=exit_status):
                data = trajectory([assistant()], exit_status)
                self.assertFalse(obs.analyze(data)["overflow"])

    def test_trailing_observation_counts_before_overflow(self):
        # The observation that filled the window sits after
        # the last assistant message and still counts.
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("a" * 30),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["overflow_step"], 1)
        self.assertEqual(result["observation_chars"], 30)

    def test_assistant_content_and_commands_never_counted(self):
        data = overflow_trajectory([
            assistant("a" * 999,
                      actions=[{"command": "b" * 999}]),
            tool("c" * 7),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["observation_chars"], 7)
        self.assertEqual(result["largest_observation_chars"], [7])


class NoOverflowTests(unittest.TestCase):
    def test_submitted_run(self):
        data = trajectory([
            {"role": "user", "content": "hello"},  # 5
            assistant(actions=[]),
            tool("done!"),                          # 5
        ], exit_status="Submitted")
        result = obs.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertIsNone(result["overflow_step"])
        self.assertIsNone(result["next_attempted_step"])
        self.assertEqual(result["assistant_steps_before_cutoff"], 1)
        self.assertEqual(result["observation_chars"], 10)
        line = obs.format_line("run1", result)
        self.assertIn("overflow=no", line)
        self.assertIn("overflow_step=none", line)
        self.assertIn("obs_scope=whole_run", line)

    def test_missing_info_means_no_overflow_found(self):
        result = obs.analyze({"messages": [assistant(), tool("hi")]})
        self.assertFalse(result["overflow"])
        self.assertFalse(result["exit_status_found"])
        self.assertEqual(result["observation_chars"], 2)

    def test_top_level_list_fallback(self):
        result = obs.analyze([assistant(), tool("abcd")])
        self.assertFalse(result["overflow"])
        self.assertEqual(result["overflow_step"], None)
        self.assertEqual(result["observation_chars"], 4)

    def test_top_level_exit_status_fallback(self):
        data = {"messages": [assistant()],
                "exit_status": "ContextWindowExceededError"}
        self.assertTrue(obs.analyze(data)["overflow"])

    def test_info_wins_over_top_level_exit_status(self):
        data = {"messages": [assistant()],
                "info": {"exit_status": "Submitted"},
                "exit_status": "ContextWindowExceededError"}
        self.assertFalse(obs.analyze(data)["overflow"])


class EmptyAndMalformedTests(unittest.TestCase):
    def test_empty_messages_with_overflow(self):
        result = obs.analyze(overflow_trajectory([]))
        self.assertTrue(result["overflow"])
        self.assertEqual(result["overflow_step"], 0)
        self.assertEqual(result["next_attempted_step"], 1)
        self.assertEqual(result["observation_chars"], 0)
        self.assertEqual(result["largest_observation_chars"], [])
        self.assertIn("largest_observation_chars=none",
                      obs.format_line("empty", result))

    def test_empty_messages_without_overflow(self):
        result = obs.analyze(trajectory([]))
        self.assertFalse(result["overflow"])
        self.assertEqual(result["messages"], 0)
        self.assertTrue(result["counts_consistent"])

    def test_no_messages_list_raises(self):
        for data in ({"info": {}}, {"messages": "nope"},
                     42, "text", None, True):
            with self.subTest(data=repr(data)):
                with self.assertRaises(ValueError):
                    obs.analyze(data)

    def test_non_dict_messages_counted_not_fatal(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            "junk entry",
            17,
            None,
            tool("abcd"),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["malformed_messages"], 3)
        self.assertEqual(result["overflow_step"], 1)
        self.assertEqual(result["observation_chars"], 4)
        self.assertTrue(result["counts_consistent"])

    def test_non_string_exit_status(self):
        data = {"messages": [assistant()],
                "info": {"exit_status": 137}}
        result = obs.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertTrue(result["exit_status_found"])
        self.assertFalse(result["exit_status_is_string"])

    def test_non_dict_info(self):
        data = {"messages": [assistant()], "info": "broken"}
        result = obs.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertFalse(result["exit_status_found"])

    def test_odd_content_counts_zero_and_tallies(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": 12345},
            {"role": "tool"},
            {"role": "tool", "content": None},
            {"role": "tool", "content": {"unexpected": "shape"}},
            tool("real"),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["observation_chars"], 4)
        self.assertEqual(result["observations"], 5)
        self.assertEqual(result["content_other"], 1)
        self.assertEqual(result["content_missing"], 2)
        self.assertEqual(result["content_dict"], 1)
        self.assertEqual(result["malformed_content"], 2)
        self.assertEqual(result["largest_observation_chars"],
                         [4, 0, 0, 0, 0])


class ContentShapeTests(unittest.TestCase):
    def test_content_list_of_strings(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "user", "content": ["abc", "de", "f"]},
        ])
        result = obs.analyze(data)
        self.assertEqual(result["observation_chars"], 6)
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
        result = obs.analyze(data)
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
        self.assertEqual(obs.analyze(data)["observation_chars"], 5)

    def test_dict_content_directly(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": {"text": "abcdef"}},
        ])
        result = obs.analyze(data)
        self.assertEqual(result["observation_chars"], 6)
        self.assertEqual(result["content_dict"], 1)

    def test_text_wins_over_content_in_one_part(self):
        # One part, one count: no double counting a part
        # that carries both keys.
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": [
                {"text": "abc", "content": "abcdefghij"}]},
        ])
        self.assertEqual(obs.analyze(data)["observation_chars"], 3)

    def test_unicode_counts_code_points_not_bytes(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("héllo"),  # 5 code points, 6 UTF-8 bytes
        ])
        self.assertEqual(obs.analyze(data)["observation_chars"], 5)


class LargestFiveTests(unittest.TestCase):
    def test_ordering_with_more_than_five(self):
        lengths = [10, 300, 5, 300, 42, 7, 1000, 42]
        messages = [assistant(actions=[])]
        messages += [tool("x" * n) for n in lengths]
        result = obs.analyze(overflow_trajectory(messages))
        self.assertEqual(result["largest_observation_chars"],
                         [1000, 300, 300, 42, 42])
        self.assertEqual(result["observation_chars"], sum(lengths))

    def test_fewer_than_five(self):
        data = overflow_trajectory([
            assistant(actions=[]), tool("aaa"), tool("b")])
        result = obs.analyze(data)
        self.assertEqual(result["largest_observation_chars"], [3, 1])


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
        result = obs.analyze(data)
        self.assertTrue(result["overflow"])
        self.assertEqual(result["overflow_step"], 2)
        self.assertEqual(result["observation_chars"], 4 + 40 + 10)
        self.assertEqual(result["largest_observation_chars"],
                         [40, 10, 4])
        self.assertEqual(result["cutoff_reason"], "overflow_marker")
        self.assertTrue(result["overflow_marker_found"])
        self.assertEqual(result["messages_after_cutoff"], 3)
        self.assertEqual(result["observations_after_cutoff"], 2)
        self.assertEqual(
            result["observation_chars_after_cutoff"],
            len("ContextWindowExceededError") + 9999)
        self.assertEqual(result["assistant_messages_total"], 3)
        self.assertTrue(result["counts_consistent"])

    def test_marker_by_error_field(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("x" * 20),
            {"role": "system",
             "extra": {"error": "ContextWindowExceededError"}},
            tool("y" * 500),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["observation_chars"], 20)
        self.assertEqual(result["messages_after_cutoff"], 2)

    def test_tool_output_mentioning_error_is_not_a_marker(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            tool("grep found ContextWindowExceededError here"),
            assistant(actions=[]),
            tool("later output"),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["cutoff_reason"], "end_of_messages")
        self.assertEqual(result["overflow_step"], 2)
        self.assertEqual(result["messages_after_cutoff"], 0)

    def test_marker_ignored_when_run_did_not_overflow(self):
        data = trajectory([
            assistant(actions=[]),
            {"role": "error",
             "content": "ContextWindowExceededError"},
            tool("after"),
        ], exit_status="Submitted")
        result = obs.analyze(data)
        self.assertFalse(result["overflow"])
        self.assertEqual(result["messages_after_cutoff"], 0)
        self.assertEqual(result["observations"], 2)


class AssistantDetectionTests(unittest.TestCase):
    def test_extra_actions_without_role_counts_as_step(self):
        data = overflow_trajectory([
            {"content": "no role here",
             "extra": {"actions": [{"command": "ls"}]}},
            tool("output"),
            {"role": "Assistant", "content": "caps role"},
            tool("more"),
        ])
        result = obs.analyze(data)
        self.assertEqual(result["overflow_step"], 2)
        self.assertEqual(result["assistant_by_role"], 1)
        self.assertEqual(result["assistant_by_extra_only"], 1)
        self.assertEqual(result["observation_chars"],
                         len("output") + len("more"))

    def test_explicit_tool_role_wins_over_extra_actions(self):
        data = overflow_trajectory([
            assistant(actions=[]),
            {"role": "tool", "content": "output",
             "extra": {"actions": [{"command": "ls"}]}},
        ])
        result = obs.analyze(data)
        self.assertEqual(result["overflow_step"], 1)
        self.assertEqual(result["observation_chars"], len("output"))
        self.assertEqual(result["assistant_by_extra_only"], 0)

    def test_role_breakdown_in_self_check_counts(self):
        data = overflow_trajectory([
            {"role": "system", "content": "s"},
            {"role": "user", "content": "u"},
            assistant(actions=[]),
            tool("t"),
            {"role": "environment", "content": "e"},
            {"content": "no role"},
        ])
        result = obs.analyze(data)
        self.assertEqual(result["role_system"], 1)
        self.assertEqual(result["role_user"], 1)
        self.assertEqual(result["role_tool"], 1)
        self.assertEqual(result["role_other"], 1)
        self.assertEqual(result["role_missing"], 1)
        self.assertEqual(result["observations"], 5)


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = obs.main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def write(self, directory, name, data):
        path = Path(directory) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_single_file_and_self_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "run_a.traj.json",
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
        self.assertTrue(lines[0].startswith("run_a.traj: "))
        self.assertIn("overflow=yes", lines[0])
        self.assertIn("overflow_step=1", lines[0])
        self.assertTrue(lines[1].startswith("run_a.traj self-check: "))
        self.assertIn("messages=3", lines[1])
        self.assertIn("counts_consistent=yes", lines[1])
        self.assertNotIn("secret", out)
        self.assertNotIn(tmp, out)

    def test_directory_recursive_sorted_json_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "b_run.json", trajectory([assistant()]))
            self.write(tmp, "nested/a_run.json",
                       overflow_trajectory([assistant(actions=[]),
                                            tool("xx")]))
            self.write(tmp, "notes.txt", "not json, not read")
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        labels = [line.split(":")[0]
                  for line in out.strip().splitlines()]
        self.assertEqual(labels, ["b_run", "a_run"])

    def test_duplicate_stems_get_suffix_not_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            one = self.write(tmp, "alpha_dir/run.json",
                             trajectory([assistant()]))
            two = self.write(tmp, "beta_dir/run.json",
                             trajectory([assistant()]))
            status, out, _err = self.run_cli([str(one), str(two)])
        self.assertEqual(status, 0)
        self.assertIn("run: overflow=no", out)
        self.assertIn("run#2: overflow=no", out)
        self.assertNotIn("alpha_dir", out)
        self.assertNotIn("beta_dir", out)

    def test_bad_files_do_not_stop_good_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = self.write(tmp, "good.json",
                              overflow_trajectory([assistant(
                                  actions=[]), tool("abcd")]))
            bad_json = self.write(tmp, "bad.json", "{not json")
            no_messages = self.write(tmp, "empty.json",
                                     {"info": {}})
            missing = Path(tmp) / "missing.json"
            status, out, err = self.run_cli(
                [str(bad_json), str(good), str(no_messages),
                 str(missing)])
        self.assertEqual(status, 2)
        self.assertIn("good: overflow=yes", out)
        self.assertIn("error: bad: invalid JSON", err)
        self.assertIn("error: empty: can't find a messages list",
                      err)
        self.assertIn("error: missing: not a file or directory",
                      err)
        self.assertNotIn(tmp, err)

    def test_empty_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, out, err = self.run_cli([tmp])
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertIn("no .json files in directory", err)

    def test_no_content_or_exit_string_printed(self):
        secret = "do-not-print-this"
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "run.json", overflow_trajectory(
                [{"role": "user", "content": secret},
                 assistant(secret, actions=[{"command": secret}]),
                 tool(secret)],
                exit_status=f"ContextWindowExceededError {secret}"))
            status, out, err = self.run_cli(
                ["--self-check", str(path)])
        self.assertEqual(status, 0)
        self.assertNotIn(secret, out)
        self.assertNotIn(secret, err)
        self.assertNotIn("ContextWindowExceededError", out)


if __name__ == "__main__":
    unittest.main()
