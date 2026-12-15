#!/usr/bin/env python3
"""Tests for top_obs_commands.py. Synthetic fixtures only.

Real trajectories NOT OPENED here; every message, command,
and content string below is invented for these tests.
"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "top_obs_commands", _HERE / "top_obs_commands.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

SECRET = "SECRETTOKENZZZ"


def assistant(*commands):
    return {
        "role": "assistant",
        "content": "thinking " + SECRET,
        "extra": {"actions": [{"command": c} for c in commands]},
    }


def obs(length, role="user"):
    return {"role": role, "content": "x" * length}


def traj(*messages, **top):
    data = {"messages": list(messages)}
    data.update(top)
    return data


def run_main(argv):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        code = tool.main(argv)
    return code, out.getvalue(), err.getvalue()


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, data):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path


class TestFirstWord(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(tool.first_word("cat file.txt"), "cat")
        self.assertEqual(tool.first_word("pytest -q"), "pytest")
        self.assertEqual(tool.first_word("python3 -m x"), "python3")

    def test_leading_spaces(self):
        self.assertEqual(tool.first_word("   grep -rn x ."), "grep")
        self.assertEqual(tool.first_word("\t\nls -la"), "ls")

    def test_env_assignment(self):
        self.assertEqual(
            tool.first_word("FOO=bar cat file"), "cat")
        self.assertEqual(
            tool.first_word("FOO=bar BAZ=qux grep x"), "grep")
        self.assertEqual(
            tool.first_word("PYTHONPATH=/a/b pytest"), "pytest")

    def test_env_assignment_only_is_none(self):
        self.assertEqual(tool.first_word("FOO=bar"), "none")

    def test_quoted_env_value_is_other(self):
        # The next token might be value text, not a program.
        self.assertEqual(
            tool.first_word('FOO="a b" cat file'), "other")
        self.assertEqual(
            tool.first_word("FOO='a cat file"), "other")

    def test_sudo(self):
        self.assertEqual(tool.first_word("sudo cat /etc/x"), "cat")
        self.assertEqual(
            tool.first_word("sudo FOO=bar grep x"), "grep")

    def test_sudo_with_flags_is_other(self):
        self.assertEqual(tool.first_word("sudo -E cat x"), "other")
        self.assertEqual(
            tool.first_word("sudo -u root cat x"), "other")

    def test_env_command(self):
        self.assertEqual(
            tool.first_word("env FOO=bar pytest"), "pytest")
        self.assertEqual(tool.first_word("env -i cat x"), "other")

    def test_path_prefix_stripped(self):
        self.assertEqual(tool.first_word("/usr/bin/grep x"), "grep")
        self.assertEqual(tool.first_word("./run.sh now"), "run.sh")
        self.assertEqual(
            tool.first_word("tools/bin/my-tool go"), "my-tool")

    def test_trailing_separator_stripped(self):
        self.assertEqual(tool.first_word("cat;"), "cat")
        self.assertEqual(tool.first_word("ls | head"), "ls")

    def test_inner_separator_is_other(self):
        self.assertEqual(tool.first_word("cat&&ls"), "other")
        self.assertEqual(tool.first_word("cat|wc"), "other")

    def test_flags_only_is_other(self):
        self.assertEqual(tool.first_word("-la"), "other")
        self.assertEqual(tool.first_word("--help"), "other")

    def test_empty_is_none(self):
        self.assertEqual(tool.first_word(""), "none")
        self.assertEqual(tool.first_word("   \n\t "), "none")
        self.assertEqual(tool.first_word(None), "none")
        self.assertEqual(tool.first_word(42), "none")

    def test_sudo_only_is_none(self):
        self.assertEqual(tool.first_word("sudo"), "none")

    def test_sanitizer_weird_tokens(self):
        for command in (
                "'cat' file", '"cat" file', "$(cat x)", "`cat`",
                "123abc go", "_hidden go", "cat(x)", "café x",
                "a/b/", "/", ".;", "cat\x00x"):
            self.assertEqual(
                tool.first_word(command), "other", command)

    def test_long_token_is_other_not_truncated(self):
        long_word = "a" * 17
        self.assertEqual(tool.first_word(long_word + " x"), "other")
        self.assertEqual(
            tool.first_word("a" * 16 + " x"), "a" * 16)

    def test_case_kept(self):
        self.assertEqual(tool.first_word("Make test"), "Make")

    def test_only_first_word_ever(self):
        word = tool.first_word("cat " + SECRET + " more")
        self.assertEqual(word, "cat")
        self.assertNotIn(SECRET, word)


class TestCommandWord(unittest.TestCase):
    def test_single_action(self):
        self.assertEqual(
            tool.command_word(assistant("grep x")), "grep")

    def test_multi_action(self):
        self.assertEqual(
            tool.command_word(assistant("cat a", "grep b")),
            "multi")

    def test_no_actions_is_none(self):
        self.assertEqual(tool.command_word(assistant()), "none")
        self.assertEqual(
            tool.command_word({"role": "assistant"}), "none")
        self.assertEqual(
            tool.command_word(
                {"role": "assistant", "extra": {}}), "none")

    def test_malformed_action_is_none(self):
        for actions in (["cat a"], [{}], [{"command": None}],
                        [{"command": 7}], [{"command": ""}]):
            message = {"role": "assistant",
                       "extra": {"actions": actions}}
            self.assertEqual(tool.command_word(message), "none")


class TestAnalyze(unittest.TestCase):
    def test_basic_top5_ordering(self):
        messages = [obs(9999, "system"), obs(8888, "user")]
        for command, length in (
                ("cat a", 100), ("grep b", 500), ("ls", 50),
                ("pytest", 300), ("python x", 200),
                ("sed y", 10), ("awk z", 400)):
            messages += [assistant(command), obs(length)]
        result = tool.analyze(traj(*messages))
        self.assertEqual(result["observations"], 7)
        self.assertEqual(result["opening_messages"], 2)
        self.assertEqual(
            result["top"],
            [(500, "grep"), (400, "awk"), (300, "pytest"),
             (200, "python"), (100, "cat")])

    def test_opening_excluded_even_if_biggest(self):
        result = tool.analyze(traj(
            obs(100000, "system"), obs(90000, "user"),
            assistant("ls"), obs(5)))
        self.assertEqual(result["top"], [(5, "ls")])
        self.assertEqual(result["opening_messages"], 2)
        self.assertEqual(result["observations"], 1)

    def test_fewer_than_five(self):
        result = tool.analyze(traj(
            assistant("cat a"), obs(30),
            assistant("ls"), obs(10)))
        self.assertEqual(result["top"], [(30, "cat"), (10, "ls")])

    def test_ties_earlier_first(self):
        result = tool.analyze(traj(
            assistant("cat a"), obs(100),
            assistant("grep b"), obs(100),
            assistant("ls"), obs(100)))
        self.assertEqual(
            result["top"],
            [(100, "cat"), (100, "grep"), (100, "ls")])
        self.assertEqual(result["top_indices"], [1, 3, 5])

    def test_multi_and_none_words(self):
        result = tool.analyze(traj(
            assistant("cat a", "grep b"), obs(50),
            assistant(), obs(40),
            {"role": "assistant", "content": "hi"}, obs(30)))
        self.assertEqual(
            result["top"],
            [(50, "multi"), (40, "none"), (30, "none")])

    def test_consecutive_observations_map_to_same_assistant(self):
        result = tool.analyze(traj(
            assistant("cat a"), obs(10), obs(20),
            assistant("ls"), obs(5)))
        self.assertEqual(
            result["top"], [(20, "cat"), (10, "cat"), (5, "ls")])
        self.assertEqual(result["observations"], 3)

    def test_assistant_by_extra_only(self):
        message = {"extra": {"actions": [{"command": "grep x"}]}}
        result = tool.analyze(traj(message, obs(12)))
        self.assertEqual(result["top"], [(12, "grep")])

    def test_explicit_non_assistant_role_wins(self):
        message = {"role": "user", "content": "y" * 9,
                   "extra": {"actions": [{"command": "grep x"}]}}
        result = tool.analyze(traj(message))
        self.assertEqual(result["opening_messages"], 1)
        self.assertEqual(result["observations"], 0)

    def test_content_shapes_match_sibling_lengths(self):
        result = tool.analyze(traj(
            assistant("cat a"),
            {"role": "user", "content": [
                "abc", {"text": "de"}, {"content": ["f", "g"]}]},
            assistant("ls"),
            {"role": "user", "content": {"text": "hijk"}},
            assistant("grep x"),
            {"role": "user"},
            assistant("sed y"),
            {"role": "user", "content": 42}))
        self.assertEqual(
            result["top"],
            [(7, "cat"), (4, "ls"), (0, "grep"), (0, "sed")])
        self.assertEqual(result["malformed_content"], 1)

    def test_malformed_messages_counted_not_fatal(self):
        result = tool.analyze(traj(
            "junk", 7, assistant("ls"), obs(3)))
        self.assertEqual(result["malformed_messages"], 2)
        self.assertEqual(result["top"], [(3, "ls")])
        self.assertEqual(tool.check_result(result),
                         (True, True, True))

    def test_overflow_marker_cutoff(self):
        data = traj(
            assistant("cat a"), obs(10),
            assistant("grep b"),
            {"role": "error",
             "content": "ContextWindowExceededError"},
            obs(99999),
            info={"exit_status": "ContextWindowExceededError"})
        result = tool.analyze(data)
        self.assertEqual(result["top"], [(10, "cat")])
        self.assertEqual(result["observations"], 1)

    def test_plain_mention_is_not_a_marker(self):
        data = traj(
            assistant("cat a"),
            {"role": "user",
             "content": "saw ContextWindowExceededError here"},
            info={"exit_status": "ContextWindowExceededError"})
        result = tool.analyze(data)
        self.assertEqual(result["observations"], 1)

    def test_no_messages_list_raises(self):
        for data in ({"receipt": 1}, 42, "text", None):
            with self.assertRaises(ValueError):
                tool.analyze(data)

    def test_top_level_list_and_fallback_keys(self):
        messages = [assistant("ls"), obs(4)]
        self.assertEqual(
            tool.analyze(messages)["top"], [(4, "ls")])
        self.assertEqual(
            tool.analyze({"trajectory": messages})["top"],
            [(4, "ls")])

    def test_check_result_catches_bad_top(self):
        result = tool.analyze(traj(
            assistant("cat a"), obs(10),
            assistant("ls"), obs(20)))
        result["top"] = [(10, "cat"), (20, "ls")]
        result["top_indices"] = [1, 3]
        sorted_ok, _w, _c = tool.check_result(result)
        self.assertFalse(sorted_ok)
        result["top"] = [(20, "bad word!"), (10, "cat")]
        _s, words_ok, _c = tool.check_result(result)
        self.assertFalse(words_ok)


class TestMain(TempDirCase):
    def good_traj(self):
        return traj(
            obs(5000, "system"),
            assistant("cat " + SECRET), obs(120),
            assistant("grep " + SECRET), obs(80))

    def test_one_line_per_task_plus_self_check(self):
        path = self.write("task-a.traj.json", self.good_traj())
        code, out, err = run_main([str(path)])
        self.assertEqual(code, 0, err)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            lines[0],
            "task-a.traj: observations=2 opening_messages=1 "
            "top5=120:cat,80:grep")
        self.assertTrue(lines[1].startswith("self_check=ok "))
        self.assertIn("tasks=1", lines[1])
        self.assertIn("top5_entries=2", lines[1])
        self.assertIn("words_sanitized=yes", lines[1])

    def test_no_secret_command_or_content_in_output(self):
        data = traj(
            {"role": "system", "content": SECRET * 10},
            assistant("cat /private/" + SECRET),
            {"role": "user", "content": SECRET * 5},
            assistant(SECRET * 2 + " run"), obs(10))
        path = self.write("task-b.json", data)
        code, out, err = run_main([str(path)])
        self.assertEqual(code, 0, err)
        self.assertNotIn(SECRET, out)
        self.assertNotIn(SECRET, err)
        self.assertNotIn("/private/", out)
        self.assertNotIn(str(self.dir), out)

    def test_directory_input_recursive_sorted(self):
        self.write("run/one.json", self.good_traj())
        self.write("run/sub/two.json", traj(
            assistant("ls"), obs(3)))
        code, out, err = run_main([str(self.dir / "run")])
        self.assertEqual(code, 0, err)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("one: "))
        self.assertTrue(lines[1].startswith("two: "))
        self.assertTrue(lines[2].startswith("self_check=ok "))

    def test_duplicate_stems_deduped(self):
        first = self.write("a/same.json", self.good_traj())
        second = self.write("b/same.json", self.good_traj())
        code, out, err = run_main([str(first), str(second)])
        self.assertEqual(code, 0, err)
        lines = out.strip().splitlines()
        self.assertTrue(lines[0].startswith("same: "))
        self.assertTrue(lines[1].startswith("same#2: "))

    def test_non_trajectory_skipped_with_summary(self):
        self.write("run/task.json", self.good_traj())
        self.write("run/canary-receipt.json", {"receipt": True})
        code, out, err = run_main([str(self.dir / "run")])
        self.assertEqual(code, 0, err)
        lines = out.strip().splitlines()
        self.assertIn("skipped_non_trajectory_json=1", lines)
        self.assertTrue(lines[-1].startswith("self_check=ok "))
        self.assertNotIn("canary", out)

    def test_no_skip_line_when_nothing_skipped(self):
        path = self.write("task.json", self.good_traj())
        _code, out, _err = run_main([str(path)])
        self.assertNotIn("skipped_non_trajectory_json", out)

    def test_all_skipped_fails_closed(self):
        self.write("run/receipt.json", {"receipt": True})
        code, out, err = run_main([str(self.dir / "run")])
        self.assertEqual(code, 2)
        self.assertIn("skipped_non_trajectory_json=1", out)
        self.assertIn("no trajectory files read", err)
        self.assertIn("self_check=ok", out)

    def test_invalid_json_fails_closed_good_files_still_print(self):
        good = self.write("good.json", self.good_traj())
        bad = self.write("bad.json", "{not json")
        code, out, err = run_main([str(good), str(bad)])
        self.assertEqual(code, 2)
        self.assertIn("good: observations=2", out)
        self.assertIn("error: bad: invalid JSON", err)
        self.assertIn("self_check=ok", out)

    def test_zero_eligible_observations_fails_closed(self):
        path = self.write("empty.json", traj(
            obs(100, "system"), obs(50, "user")))
        code, out, err = run_main([str(path)])
        self.assertEqual(code, 2)
        self.assertIn(
            "empty: observations=0 opening_messages=2 top5=none",
            out)
        self.assertIn("no eligible observations", err)

    def test_missing_path_and_empty_directory_fail(self):
        code, out, err = run_main([str(self.dir / "nope.json")])
        self.assertEqual(code, 2)
        self.assertIn("not a file or directory", err)
        self.assertIn("self_check=ok", out)
        (self.dir / "bare").mkdir()
        code, _out, err = run_main([str(self.dir / "bare")])
        self.assertEqual(code, 2)
        self.assertIn("no .json files in directory", err)

    def test_fewer_than_five_via_cli(self):
        path = self.write("small.json", traj(
            assistant("ls"), obs(3)))
        code, out, err = run_main([str(path)])
        self.assertEqual(code, 0, err)
        self.assertIn("top5=3:ls", out)


if __name__ == "__main__":
    unittest.main()
