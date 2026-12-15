#!/usr/bin/env python3
"""Tests for reread_detector.py. Every fixture is synthetic.

Paths in fixtures are made up and exist only to check
that they don't leak into output and that matching works
the way the module docstring says it does.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reread_detector as rd


def assistant(*commands):
    return {"role": "assistant", "content": "working",
            "extra": {"actions": [{"command": c}
                                  for c in commands]}}


def observation(text="output"):
    return {"role": "tool", "content": text}


def traj(*steps):
    """A trajectory from steps, each observed in turn.

    A step is a command string, a list of command strings
    for several actions in one step, or None for a
    text-only step.
    """
    messages = [{"role": "system", "content": "prompt"},
                {"role": "user", "content": "task"}]
    for step in steps:
        if step is None:
            messages.append({"role": "assistant",
                             "content": "thinking"})
        elif isinstance(step, list):
            messages.append(assistant(*step))
        else:
            messages.append(assistant(step))
        messages.append(observation())
    return {"messages": messages}


def analyze(*steps):
    return rd.analyze(traj(*steps))


def refs(command, seq=0):
    return rd.parse_command(command, seq)["refs"]


def run_cli(*names):
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        status = rd.main(list(names))
    return status, out.getvalue(), err.getvalue()


class BasicCountingTests(unittest.TestCase):
    def test_single_read_isnt_a_reread(self):
        result = analyze("cat src/main.py")
        self.assertEqual(result["read_commands"], 1)
        self.assertEqual(result["read_refs"], 1)
        self.assertEqual(result["distinct_files"], 1)
        self.assertEqual(result["repeated_files"], 0)
        self.assertEqual(result["reread_events"], 0)
        self.assertEqual(result["reread_steps"], [])
        self.assertEqual(result["repeat_groups"], [])

    def test_same_file_twice(self):
        result = analyze("cat a.py", "grep x b.py", "cat a.py")
        self.assertEqual(result["assistant_steps"], 3)
        self.assertEqual(result["reread_events"], 1)
        self.assertEqual(result["reread_steps"], [3])
        self.assertEqual(result["repeat_groups"], [(1, [3])])

    def test_three_reads_keep_every_reread_step(self):
        result = analyze("cat a.py", "cat a.py", "cat a.py")
        self.assertEqual(result["reread_events"], 2)
        self.assertEqual(result["reread_steps"], [2, 3])
        self.assertEqual(result["repeat_groups"], [(1, [2, 3])])

    def test_two_files_interleaved(self):
        result = analyze("cat a.py", "cat b.py",
                         "cat a.py", "cat b.py")
        self.assertEqual(result["distinct_files"], 2)
        self.assertEqual(result["repeated_files"], 2)
        self.assertEqual(result["reread_steps"], [3, 4])
        self.assertEqual(result["repeat_groups"],
                         [(1, [3]), (2, [4])])

    def test_groups_ordered_by_first_reference(self):
        # Both files are first read at step 1; the group
        # order follows reference order, not reread order.
        result = analyze("cat a.py b.py", "cat b.py", "cat a.py")
        self.assertEqual(result["reread_steps"], [2, 3])
        self.assertEqual(result["repeat_groups"],
                         [(1, [3]), (1, [2])])

    def test_multiple_files_one_command(self):
        result = analyze("cat a.py b.py c.py", "head b.py")
        self.assertEqual(result["read_refs"], 4)
        self.assertEqual(result["distinct_files"], 3)
        self.assertEqual(result["reread_steps"], [2])

    def test_same_file_twice_in_one_command(self):
        result = analyze("cat a.py a.py")
        self.assertEqual(result["read_refs"], 2)
        self.assertEqual(result["reread_steps"], [1])
        self.assertEqual(result["repeat_groups"], [(1, [1])])

    def test_distinct_files_no_reread(self):
        result = analyze("cat a.py", "cat b.py", "cat c.py")
        self.assertEqual(result["reread_events"], 0)
        self.assertEqual(result["distinct_files"], 3)

    def test_every_named_program_matches_cat(self):
        for command in ("head a.py", "tail a.py",
                        "sed -n '1,9p' a.py", "less a.py"):
            with self.subTest(command=command):
                result = analyze("cat a.py", command)
                self.assertEqual(result["reread_steps"], [2])

    def test_other_programs_arent_reads(self):
        result = analyze("grep x a.py", "python a.py",
                         "cp a.py b.py", "bash -c 'cat a.py'",
                         "xargs cat < list.txt")
        self.assertEqual(result["read_commands"], 0)
        self.assertEqual(result["read_refs"], 0)

    def test_program_name_is_case_sensitive(self):
        result = analyze("CAT a.py", "cat a.py")
        self.assertEqual(result["read_refs"], 1)
        self.assertEqual(result["reread_events"], 0)

    def test_path_is_case_sensitive(self):
        result = analyze("cat A.py", "cat a.py")
        self.assertEqual(result["distinct_files"], 2)
        self.assertEqual(result["reread_events"], 0)

    def test_text_only_step_still_numbers_steps(self):
        result = analyze("cat a.py", None, "cat a.py")
        self.assertEqual(result["assistant_steps"], 3)
        self.assertEqual(result["reread_steps"], [3])


class FlagTests(unittest.TestCase):
    def test_cat_flags(self):
        for command in ("cat -n a.py", "cat --number a.py",
                        "cat -ns a.py", "cat a.py -n",
                        "cat --show-all --squeeze-blank a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_head_flags(self):
        for command in ("head -n 5 a.py", "head -n5 a.py",
                        "head --lines=5 a.py",
                        "head --lines 5 a.py", "head -5 a.py",
                        "head -c 100 a.py", "head -q -n 5 a.py",
                        "head a.py -n 5 b.py"):
            with self.subTest(command=command):
                expected = refs("cat a.py b.py") \
                    if command.endswith("b.py") \
                    else refs("cat a.py")
                self.assertEqual(refs(command), expected)

    def test_tail_flags(self):
        for command in ("tail -n +5 a.py", "tail -f a.py",
                        "tail --follow=name a.py",
                        "tail -20 a.py", "tail +20 a.py",
                        "tail --sleep-interval=0.5 a.py",
                        "tail -s 0.5 -n 3 a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_sed_forms(self):
        for command in ("sed -n '10,20p' a.py",
                        "sed 's/x/y/' a.py",
                        "sed -e '1p' -e '2p' a.py",
                        "sed --expression=1p a.py",
                        "sed -i 's/x/y/' a.py",
                        "sed -i.bak 's/x/y/' a.py",
                        "sed -ni 's/x/y/' a.py",
                        "sed --in-place 's/x/y/' a.py",
                        "sed -nE '1p' a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_sed_script_file_is_also_read(self):
        self.assertEqual(refs("sed -f script.sed a.py"),
                         refs("cat a.py script.sed"))
        self.assertEqual(refs("sed --file=script.sed a.py"),
                         refs("cat a.py script.sed"))
        # A script file with stdin input still counts.
        self.assertEqual(refs("sed -f script.sed"),
                         refs("cat script.sed"))

    def test_sed_line_length_doesnt_supply_a_script(self):
        # Regression: --line-length takes a value but isn't
        # a script, so the first positional stays the script.
        self.assertEqual(
            refs("sed --line-length=80 '1p' a.py"),
            refs("cat a.py"))

    def test_less_flags(self):
        for command in ("less -N a.py", "less -R a.py",
                        "less +G a.py", "less +/pattern a.py",
                        "less -p pattern a.py",
                        "less -j10 a.py", "less -j 10 a.py",
                        "less --line-numbers a.py",
                        "less -NSR a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_less_key_and_tags_files_are_read(self):
        self.assertEqual(refs("less -k keys.txt a.py"),
                         refs("cat a.py keys.txt"))
        self.assertEqual(refs("less -T tags a.py"),
                         refs("cat a.py tags"))

    def test_less_log_file_isnt_read(self):
        self.assertEqual(refs("less -o session.log a.py"),
                         refs("cat a.py"))

    def test_unknown_flag_fails_closed(self):
        for command in ("cat --bogus a.py", "cat -z a.py",
                        "head --lin 5 a.py",
                        "sed --bogus '1p' a.py",
                        "less --bogus a.py",
                        "cat a.py --bogus b.py"):
            with self.subTest(command=command):
                parsed = rd.parse_command(command, 0)
                self.assertEqual(parsed["refs"], [])
                self.assertEqual(parsed["unparsed"], 1)
                self.assertEqual(parsed["read_commands"], 1)

    def test_missing_or_bad_flag_value_fails_closed(self):
        for command in ("head -n", "head -n a.py",
                        "head --lines", "sed -e",
                        "less -p", "tail --pid=abc a.py"):
            with self.subTest(command=command):
                parsed = rd.parse_command(command, 0)
                self.assertEqual(parsed["refs"], [])
                self.assertEqual(parsed["unparsed"], 1)

    def test_double_dash_ends_flags(self):
        self.assertEqual(refs("cat -- -n"), refs("cat ./-n"))
        self.assertEqual(refs("sed -n '1p' -- -weird.py"),
                         refs("cat ./-weird.py"))
        self.assertEqual(refs("less -- +notes.txt"),
                         refs("cat ./+notes.txt"))

    def test_help_and_version_name_no_file(self):
        for command in ("cat --help a.py", "head --version a.py"):
            parsed = rd.parse_command(command, 0)
            self.assertEqual(parsed["refs"], [])
            self.assertEqual(parsed["no_file"], 1)

    def test_no_file_segments_are_counted_not_guessed(self):
        result = analyze("cat -", "cat", "sed '1p'",
                         "less +G", "cat /dev/null",
                         "cat https://example.invalid/a.py")
        self.assertEqual(result["read_commands"], 6)
        self.assertEqual(result["no_file_read_commands"], 6)
        self.assertEqual(result["read_refs"], 0)


class ShellShapeTests(unittest.TestCase):
    def test_cd_with_and_and_semicolon(self):
        self.assertEqual(refs("cd sub && cat a.py"),
                         refs("cat sub/a.py"))
        self.assertEqual(refs("cd sub; head a.py"),
                         refs("cat sub/a.py"))

    def test_cd_parent_reference_normalizes(self):
        self.assertEqual(refs("cd sub && cat ../a.py"),
                         refs("cat a.py"))
        self.assertEqual(refs("cat ./a.py"), refs("cat a.py"))
        self.assertEqual(refs("cat sub/../a.py"),
                         refs("cat a.py"))
        self.assertEqual(refs("cat a//b.py"), refs("cat a/b.py"))

    def test_cd_absolute_matches_absolute(self):
        self.assertEqual(refs("cd /work && cat a.py"),
                         refs("cat /work/a.py"))
        self.assertNotEqual(refs("cat a.py"),
                            refs("cat /work/a.py"))

    def test_cd_joined_by_or_pipe_or_background_doesnt_apply(self):
        for command in ("cd sub || cat a.py",
                        "cd sub | cat a.py",
                        "cd sub & cat a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_cd_inside_parentheses_doesnt_leak(self):
        self.assertEqual(refs("(cd sub && cat a.py); cat a.py"),
                         refs("cat sub/a.py a.py"))
        self.assertEqual(refs("(cd sub); cat a.py"),
                         refs("cat a.py"))

    def test_chained_cd(self):
        self.assertEqual(refs("cd a && cd b && cat f.py"),
                         refs("cat a/b/f.py"))
        self.assertEqual(refs("cd a/b && cd .. && cat f.py"),
                         refs("cat a/f.py"))

    def test_cd_doesnt_carry_into_the_next_step(self):
        result = analyze("cd sub && cat a.py", "cat a.py")
        self.assertEqual(result["distinct_files"], 2)
        self.assertEqual(result["reread_events"], 0)

    def test_unknown_cd_matches_only_within_one_command(self):
        within = refs("cd - && cat a.py; cat a.py")
        self.assertEqual(len(within), 2)
        self.assertEqual(within[0], within[1])
        result = analyze("cd - && cat a.py", "cd - && cat a.py")
        self.assertEqual(result["distinct_files"], 2)
        self.assertEqual(result["reread_events"], 0)
        result = analyze("cd && cat a.py", "cat a.py")
        self.assertEqual(result["reread_events"], 0)

    def test_compound_commands(self):
        result = analyze("cat a.py && grep x b.py; cat a.py")
        self.assertEqual(result["read_commands"], 2)
        self.assertEqual(result["reread_steps"], [1])
        self.assertEqual(refs("cat a.py | head -n 5"),
                         refs("cat a.py"))
        self.assertEqual(refs("ls && cat a.py || cat b.py"),
                         refs("cat a.py b.py"))

    def test_newlines_comments_and_quoting(self):
        self.assertEqual(refs("cat a.py\ncat b.py"),
                         refs("cat a.py b.py"))
        self.assertEqual(refs("cat a.py # cat b.py\ncat c.py"),
                         refs("cat a.py c.py"))
        self.assertEqual(refs("cat 'a;b.py'"), refs('cat "a;b.py"'))
        self.assertEqual(refs("cat 'my file.py'"),
                         refs('cat "my file.py"'))
        self.assertEqual(refs("cat a\\ b.py"),
                         refs("cat 'a b.py'"))

    def test_heredoc_body_isnt_a_command(self):
        command = ("cat <<EOF\ncat fake.py\nEOF\ncat real.py")
        self.assertEqual(refs(command), refs("cat real.py"))
        command = "python3 <<'PY'\nprint('x')\nPY\ncat real.py"
        self.assertEqual(refs(command), refs("cat real.py"))

    def test_prefixes_and_program_paths(self):
        for command in ("FOO=1 cat a.py", "sudo cat a.py",
                        "env FOO=1 cat a.py", "/bin/cat a.py",
                        "./cat a.py", "FOO='a b' cat a.py",
                        "time cat a.py", "! cat a.py"):
            with self.subTest(command=command):
                self.assertEqual(refs(command), refs("cat a.py"))

    def test_flagged_prefix_fails_closed(self):
        for command in ("sudo -n cat a.py", "env -i cat a.py",
                        "time -p cat a.py"):
            with self.subTest(command=command):
                parsed = rd.parse_command(command, 0)
                self.assertEqual(parsed["refs"], [])
                self.assertEqual(parsed["unparsed"], 1)
        # No eligible program after the flags: not counted.
        parsed = rd.parse_command("sudo -n ls", 0)
        self.assertEqual(parsed["read_commands"], 0)

    def test_redirections(self):
        self.assertEqual(refs("cat < a.py"), refs("cat a.py"))
        self.assertEqual(refs("cat a.py > out.txt"),
                         refs("cat a.py"))
        self.assertEqual(refs("cat a.py 2>/dev/null"),
                         refs("cat a.py"))
        self.assertEqual(refs("sed '1p' < a.py"),
                         refs("cat a.py"))
        parsed = rd.parse_command("cat > out.txt", 0)
        self.assertEqual(parsed["no_file"], 1)
        parsed = rd.parse_command("sed < a.py", 0)
        self.assertEqual(parsed["unparsed"], 1)

    def test_substitution_fails_closed(self):
        for command in ("cat $(ls)", "cat `ls`",
                        "cat <(ls)", "cat a.py $(ls)"):
            with self.subTest(command=command):
                parsed = rd.parse_command(command, 0)
                self.assertEqual(parsed["refs"], [])
                self.assertEqual(parsed["unparsed"], 1)

    def test_bad_quoting_fails_closed(self):
        parsed = rd.parse_command("cat 'a.py", 0)
        self.assertEqual(parsed["read_commands"], 1)
        self.assertEqual(parsed["unparsed"], 1)
        parsed = rd.parse_command("grep 'a.py", 0)
        self.assertEqual(parsed["read_commands"], 0)

    def test_literals_arent_expanded(self):
        self.assertEqual(refs("cat *.py"), refs("cat *.py"))
        self.assertNotEqual(refs("cat $FILE"), refs("cat a.py"))
        self.assertNotEqual(refs("cat ~/a.py"), refs("cat a.py"))
        self.assertEqual(refs("cd ~ && cat a.py"),
                         refs("cat ~/a.py"))
        self.assertEqual(refs("cd $HOME && cat a.py"),
                         refs("cat $HOME/a.py"))

    def test_keywords_and_brace_group(self):
        self.assertEqual(
            refs("if cat a.py; then cat b.py; fi"),
            refs("cat a.py b.py"))
        self.assertEqual(refs("{ cat a.py; }"), refs("cat a.py"))

    def test_glued_operators_and_nested_cd(self):
        self.assertEqual(refs("cat a.py &&(cat b.py)"),
                         refs("cat a.py b.py"))
        self.assertEqual(refs("(cat a.py);cat b.py"),
                         refs("cat a.py b.py"))
        self.assertEqual(refs("cat a.py>out.txt"),
                         refs("cat a.py"))
        # The outer directory survives a parenthesized cd.
        self.assertEqual(
            refs("cd sub && (cd inner && cat a.py); cat a.py"),
            refs("cat sub/inner/a.py sub/a.py"))
        self.assertEqual(
            refs("cd sub && cat a.py && cd .. && cat a.py"),
            refs("cat sub/a.py a.py"))

    def test_assignment_after_program_is_a_file(self):
        self.assertEqual(refs("cat FOO=bar"),
                         refs("cat ./FOO=bar"))


class MappingTests(unittest.TestCase):
    def test_opening_messages_arent_observations(self):
        result = analyze("cat a.py")
        self.assertEqual(result["opening_messages"], 2)
        self.assertEqual(result["observations"], 1)

    def test_several_actions_one_step(self):
        result = analyze(["cat a.py", "head a.py"], "cat b.py")
        self.assertEqual(result["assistant_steps"], 2)
        self.assertEqual(result["reread_steps"], [1])
        self.assertEqual(result["repeat_groups"], [(1, [1])])

    def test_several_observations_count_the_step_once(self):
        data = traj("cat a.py")
        data["messages"].append(observation("again"))
        data["messages"].append(assistant("cat a.py"))
        data["messages"].append(observation())
        result = rd.analyze(data)
        self.assertEqual(result["observations"], 3)
        self.assertEqual(result["read_refs"], 2)
        self.assertEqual(result["reread_steps"], [2])

    def test_unobserved_final_step_is_tallied_and_excluded(self):
        data = traj("cat a.py")
        data["messages"].append(assistant("cat a.py"))
        result = rd.analyze(data)
        self.assertEqual(result["reread_events"], 0)
        self.assertEqual(result["unobserved_read_commands"], 1)
        self.assertEqual(result["unobserved_read_refs"], 1)

    def test_unobserved_middle_step_doesnt_seed_the_seen_set(self):
        data = {"messages": [
            {"role": "user", "content": "task"},
            assistant("cat a.py"),
            assistant("cat a.py"),
            observation(),
        ]}
        result = rd.analyze(data)
        self.assertEqual(result["reread_events"], 0)
        self.assertEqual(result["read_refs"], 1)
        self.assertEqual(result["unobserved_read_refs"], 1)

    def test_assistant_by_extra_and_role_case(self):
        data = {"messages": [
            {"role": "user", "content": "task"},
            {"content": "x",
             "extra": {"actions": [{"command": "cat a.py"}]}},
            observation(),
            {"role": "Assistant",
             "extra": {"actions": [{"command": "cat a.py"}]}},
            observation(),
        ]}
        result = rd.analyze(data)
        self.assertEqual(result["assistant_steps"], 2)
        self.assertEqual(result["reread_steps"], [2])

    def test_explicit_non_assistant_role_wins_over_extra(self):
        data = {"messages": [
            {"role": "user", "content": "task",
             "extra": {"actions": [{"command": "cat a.py"}]}},
            assistant("cat a.py"),
            observation(),
        ]}
        result = rd.analyze(data)
        self.assertEqual(result["opening_messages"], 1)
        self.assertEqual(result["read_refs"], 1)
        self.assertEqual(result["reread_events"], 0)

    def test_overflow_cutoff_excludes_later_reads(self):
        data = traj("cat a.py", "cat a.py")
        data["info"] = {"exit_status":
                        "ContextWindowExceededError"}
        data["messages"].insert(4, {
            "role": "error",
            "content": "ContextWindowExceededError"})
        result = rd.analyze(data)
        self.assertEqual(result["read_refs"], 1)
        self.assertEqual(result["reread_events"], 0)

    def test_overflow_exit_without_marker_counts_everything(self):
        data = traj("cat a.py", "cat a.py")
        data["info"] = {"exit_status":
                        "ContextWindowExceededError"}
        result = rd.analyze(data)
        self.assertEqual(result["reread_steps"], [2])

    def test_tool_output_mentioning_overflow_isnt_a_marker(self):
        data = traj("cat a.py", "cat a.py")
        data["info"] = {"exit_status":
                        "ContextWindowExceededError"}
        data["messages"][3] = observation(
            "saw ContextWindowExceededError in a log")
        result = rd.analyze(data)
        self.assertEqual(result["reread_steps"], [2])

    def test_malformed_messages_and_actions_are_tallied(self):
        data = {"messages": [
            {"role": "user", "content": "task"},
            "not a dict",
            {"role": "assistant",
             "extra": {"actions": "cat a.py"}},
            observation(),
            {"role": "assistant", "extra": {"actions": [
                "nope", {"no_command": 1}, {"command": 7},
                {"command": "  "}, {"command": "cat a.py"}]}},
            observation(),
        ]}
        result = rd.analyze(data)
        self.assertEqual(result["malformed_messages"], 1)
        self.assertEqual(result["malformed_actions"], 5)
        self.assertEqual(result["read_refs"], 1)

    def test_malformed_content_is_tallied(self):
        data = traj("cat a.py")
        data["messages"][3] = {"role": "tool", "content": 42}
        result = rd.analyze(data)
        self.assertEqual(result["malformed_content"], 1)
        self.assertEqual(result["observations"], 1)

    def test_messages_fallback_shapes(self):
        bare = traj("cat a.py", "cat a.py")["messages"]
        self.assertEqual(rd.analyze(bare)["reread_steps"], [2])
        for key in ("trajectory", "history"):
            result = rd.analyze({key: bare})
            self.assertEqual(result["reread_steps"], [2])

    def test_no_messages_list_raises(self):
        with self.assertRaises(ValueError):
            rd.analyze({"receipt": True})


class OutputAndCliTests(unittest.TestCase):
    def write(self, directory, name, data):
        path = Path(directory) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        elif isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_format_line_exact(self):
        result = analyze("cat a.py", "cat a.py")
        self.assertEqual(
            rd.format_line("task1", result),
            "task1: observations=2 opening_messages=2 "
            "assistant_steps=2 read_commands=2 read_refs=2 "
            "distinct_files=1 repeated_files=1 "
            "reread_events=1 reread_steps=2 "
            "repeat_groups=1>2 no_file_read_commands=0 "
            "unparsed_read_commands=0 "
            "unobserved_read_commands=0 "
            "unobserved_read_refs=0 malformed_actions=0")

    def test_format_line_none_markers(self):
        line = rd.format_line("task1", analyze("ls"))
        self.assertIn("reread_steps=none", line)
        self.assertIn("repeat_groups=none", line)

    def test_self_check_line(self):
        line, ok = rd.format_self_check(
            [analyze("cat a.py", "cat a.py")])
        self.assertTrue(ok)
        self.assertTrue(line.startswith("self_check=ok "))
        self.assertIn("tasks=1", line)
        self.assertIn("reread_events_total=1", line)
        self.assertIn("steps_consistent=yes", line)
        self.assertIn("counts_consistent=yes", line)
        self.assertIn("output_sanitized=yes", line)

    def test_self_check_catches_tampering(self):
        result = analyze("cat a.py", "cat a.py")
        broken = dict(result, reread_steps=[9])
        self.assertFalse(rd.check_result(broken)[0])
        broken = dict(result, distinct_files=5)
        self.assertFalse(rd.check_result(broken)[1])

    def test_output_never_carries_paths_or_content(self):
        secret = "private/secret_name.py"
        data = traj(f"cat {secret}", f"cat {secret}")
        data["messages"][3] = observation("secret content here")
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "run1.traj.json", data)
            status, out, err = run_cli(str(path))
        self.assertEqual(status, 0)
        digest = hashlib.sha256(
            f"rel:{secret}".encode()).hexdigest()
        for text in (out, err):
            self.assertNotIn("secret_name", text)
            self.assertNotIn("secret content", text)
            self.assertNotIn("cat ", text)
            self.assertNotIn(digest, text)
            self.assertNotIn(tmp, text)

    def test_directory_input_recursive_and_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "b/run.traj.json",
                       traj("cat a.py", "cat a.py"))
            self.write(tmp, "a/run.traj.json", traj("cat a.py"))
            status, out, _err = run_cli(tmp)
        self.assertEqual(status, 0)
        lines = out.strip().splitlines()
        self.assertTrue(lines[0].startswith("run.traj:"))
        self.assertTrue(lines[1].startswith("run.traj#2:"))
        self.assertIn("reread_events=0", lines[0])
        self.assertIn("reread_events=1", lines[1])
        self.assertTrue(lines[2].startswith("self_check=ok"))

    def test_mixed_file_and_directory_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            one = self.write(tmp, "one.json", traj("cat a.py"))
            self.write(tmp, "sub/two.json", traj("cat b.py"))
            status, out, _err = run_cli(
                str(one), str(Path(tmp) / "sub"))
        self.assertEqual(status, 0)
        self.assertIn("one:", out)
        self.assertIn("two:", out)

    def test_non_trajectory_json_is_skipped_quietly(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "receipt.json", {"total": 3})
            self.write(tmp, "run.json", traj("cat a.py"))
            status, out, _err = run_cli(tmp)
        self.assertEqual(status, 0)
        self.assertIn("skipped_non_trajectory_json=1", out)

    def test_all_skipped_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "receipt.json", {"total": 3})
            status, out, err = run_cli(str(path))
        self.assertEqual(status, 2)
        self.assertIn("skipped_non_trajectory_json=1", out)
        self.assertIn("no trajectory files read", err)

    def test_invalid_json_fails_but_good_files_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, "bad.json", "{not json")
            self.write(tmp, "good.json", traj("cat a.py"))
            status, out, err = run_cli(tmp)
        self.assertEqual(status, 2)
        self.assertIn("good:", out)
        self.assertIn("error: bad: invalid JSON", err)
        self.assertIn("self_check=ok", out)

    def test_invalid_utf8_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "bad.json", b"\xff\xfe{}")
            status, _out, err = run_cli(str(path))
        self.assertEqual(status, 2)
        self.assertIn("not valid UTF-8", err)

    def test_missing_path_and_empty_directory_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, _out, err = run_cli(
                str(Path(tmp) / "missing.json"))
            self.assertEqual(status, 2)
            self.assertIn("not a file or directory", err)
            status, _out, err = run_cli(tmp)
            self.assertEqual(status, 2)
            self.assertIn("no .json files in directory", err)

    def test_zero_observations_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "empty.json", {"messages": []})
            status, out, err = run_cli(str(path))
        self.assertEqual(status, 2)
        self.assertIn("observations=0", out)
        self.assertIn("no eligible observations", err)

    def test_no_reads_is_a_clean_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "run.json",
                              traj("ls", "grep x a.py"))
            status, out, _err = run_cli(str(path))
        self.assertEqual(status, 0)
        self.assertIn("read_refs=0", out)
        self.assertIn("reread_steps=none", out)


if __name__ == "__main__":
    unittest.main()
