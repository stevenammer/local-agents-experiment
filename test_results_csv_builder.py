#!/usr/bin/env python3
"""Tests for results_csv_builder.py and the shared fixtures.

Everything here runs on fake logs, fake trajectories, and the
fixtures next to this file. traj_tokens.py is stubbed by path
injection, so the tests don't depend on files outside this
folder. One integration test uses the real traj_tokens.py when
it's present in the workspace layout, and skips when it isn't.

Run with: python3 -m unittest test_results_csv_builder -v
"""

import contextlib
import csv
import io
import json
import os
import tempfile
import unittest

import results_csv_builder as builder

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")
REAL_TRAJ_TOKENS = os.path.join(
    HERE, "..", "..", "night-queue5", "out", "traj_tokens.py")

# Canned totals for the stub below, keyed by fixture task id.
# They match the usage invented in the fixture files.
FIXTURE_TOTALS = {
    "fixture-clean-pass": 4740,
    "fixture-context-overflow": 122750,
    "fixture-git-commit-empty-diff": 4080,
}

STUB_TRAJ_TOKENS = '''
"""Stub traj_tokens.py for tests. It isn't the real tool."""

TOTALS = %r


def summarize(data):
    task = data.get("info", {}).get("instance_id")
    total = TOTALS.get(task, 100)
    return {"steps": [], "assistant_steps": 1,
            "steps_with_usage": 1, "prompt_tokens": total,
            "completion_tokens": 0, "total_tokens": total}
''' % (FIXTURE_TOTALS,)


def stub_summarize(data):
    """summarize() stand-in driven by a _stub key in fake data."""
    stub = data.get("_stub", {}) if isinstance(data, dict) else {}
    if stub.get("raise"):
        raise ValueError("stub usage error")
    return {
        "steps": [],
        "assistant_steps": stub.get("steps", 1),
        "steps_with_usage": stub.get("reported", 1),
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": stub.get("total", 100),
    }


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def write_traj(directory, name, data):
    return write(os.path.join(directory, name), json.dumps(data))


def run_main(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), \
            contextlib.redirect_stderr(stderr):
        code = builder.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class ParseLogTest(unittest.TestCase):
    def test_pass_fail_comments_and_case(self):
        results, warnings = builder.parse_log(
            "# scoring run\n\nt1 PASS\nt2 fail\n  t3   Pass  \n")
        self.assertEqual(results,
                         {"t1": True, "t2": False, "t3": True})
        self.assertEqual(list(results), ["t1", "t2", "t3"])
        self.assertEqual(warnings, [])

    def test_malformed_lines_warn_and_skip(self):
        results, warnings = builder.parse_log(
            "t1 PASS\nlonely\nt2 MAYBE\nt3 PASS extra\n")
        self.assertEqual(results, {"t1": True})
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all("malformed" in w for w in warnings))

    def test_duplicate_same_result_warns_and_keeps_first(self):
        results, warnings = builder.parse_log("t1 PASS\nt1 PASS\n")
        self.assertEqual(results, {"t1": True})
        self.assertEqual(len(warnings), 1)
        self.assertIn("duplicate", warnings[0])

    def test_duplicate_conflicting_result_is_an_error(self):
        with self.assertRaises(ValueError):
            builder.parse_log("t1 PASS\nt1 FAIL\n")


class BuildRowsTest(unittest.TestCase):
    def test_join_order_and_blanks(self):
        rows, warnings = builder.build_rows(
            {"t2": True, "t1": False},
            {"t1": 500, "t3": 700}, "K")
        self.assertEqual(rows, [
            {"task": "t2", "arm": "K", "vault_pass": "pass",
             "tokens": ""},
            {"task": "t1", "arm": "K", "vault_pass": "fail",
             "tokens": 500},
            {"task": "t3", "arm": "K", "vault_pass": "",
             "tokens": 700},
        ])
        self.assertEqual(len(warnings), 2)
        self.assertIn("no trajectory", warnings[0])
        self.assertIn("no log line", warnings[1])

    def test_no_trajectories_leaves_tokens_blank(self):
        rows, warnings = builder.build_rows({"t1": True}, None, "A")
        self.assertEqual(rows[0]["tokens"], "")
        self.assertEqual(len(warnings), 1)

    def test_empty_arm_is_an_error(self):
        with self.assertRaises(ValueError):
            builder.build_rows({"t1": True}, {}, "  ")

    def test_csv_header_is_exactly_report_fills_columns(self):
        text = builder.rows_to_csv([
            {"task": "t1", "arm": "K", "vault_pass": "pass",
             "tokens": 42},
            {"task": "t2", "arm": "K", "vault_pass": "",
             "tokens": ""}])
        self.assertEqual(text, "task,arm,vault_pass,tokens\n"
                               "t1,K,pass,42\n"
                               "t2,K,,\n")
        parsed = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(parsed[1]["vault_pass"], "")
        self.assertEqual(parsed[1]["tokens"], "")


class CollectTrajectoriesTest(unittest.TestCase):
    def test_task_id_from_filename_and_recursion(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_traj(tmp, "t1.traj.json", {"messages": []})
            sub = os.path.join(tmp, "nested")
            os.mkdir(sub)
            write_traj(sub, "t2.json", {"messages": []})
            write(os.path.join(tmp, "notes.txt"), "ignored")
            tokens, warnings = builder.collect_trajectories(
                tmp, stub_summarize)
        self.assertEqual(tokens, {"t1": 100, "t2": 100})
        self.assertEqual(warnings, [])

    def test_internal_id_beats_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_traj(tmp, "whatever.json",
                       {"info": {"instance_id": "real-task"},
                        "messages": []})
            tokens, _ = builder.collect_trajectories(
                tmp, stub_summarize)
        self.assertEqual(list(tokens), ["real-task"])

    def test_missing_partial_and_bad_usage_leave_blank(self):
        cases = [
            ({"steps": 0, "reported": 0}, "no assistant"),
            ({"steps": 2, "reported": 0}, "no usage"),
            ({"steps": 2, "reported": 1}, "partial"),
            ({"raise": True}, "unusable usage"),
        ]
        for stub, phrase in cases:
            with self.subTest(phrase=phrase), \
                    tempfile.TemporaryDirectory() as tmp:
                write_traj(tmp, "t1.json",
                           {"messages": [], "_stub": stub})
                tokens, warnings = builder.collect_trajectories(
                    tmp, stub_summarize)
                self.assertEqual(tokens, {"t1": None})
                self.assertEqual(len(warnings), 1)
                self.assertIn(phrase, warnings[0])

    def test_unreadable_trajectory_warns_and_leaves_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "t1.json"), "{not json")
            tokens, warnings = builder.collect_trajectories(
                tmp, stub_summarize)
        self.assertEqual(tokens, {"t1": None})
        self.assertIn("can't read", warnings[0])

    def test_duplicate_task_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_traj(tmp, "t1.json", {"messages": []})
            sub = os.path.join(tmp, "again")
            os.mkdir(sub)
            write_traj(sub, "t1.json", {"messages": []})
            with self.assertRaises(ValueError):
                builder.collect_trajectories(tmp, stub_summarize)

    def test_missing_directory_is_an_error(self):
        with self.assertRaises(ValueError):
            builder.collect_trajectories(
                os.path.join(HERE, "no-such-dir"), stub_summarize)

    def test_no_summarize_means_no_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_traj(tmp, "t1.json", {"messages": []})
            tokens, warnings = builder.collect_trajectories(tmp, None)
        self.assertEqual(tokens, {"t1": None})
        self.assertEqual(warnings, [])


class LoadTrajTokensTest(unittest.TestCase):
    def test_explicit_file_and_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(os.path.join(tmp, "traj_tokens.py"),
                         STUB_TRAJ_TOKENS)
            for given in (path, tmp):
                module = builder.load_traj_tokens(given)
                summary = module.summarize(
                    {"info": {"instance_id": "fixture-clean-pass"}})
                self.assertEqual(summary["total_tokens"], 4740)

    def test_explicit_missing_path_is_an_error(self):
        with self.assertRaises(ImportError):
            builder.load_traj_tokens(
                os.path.join(HERE, "no-such-traj_tokens.py"))

    def test_module_without_summarize_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(os.path.join(tmp, "traj_tokens.py"),
                         "VALUE = 1\n")
            with self.assertRaises(ImportError):
                builder.load_traj_tokens(path)


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stub = write(
            os.path.join(self.tmp.name, "traj_tokens.py"),
            STUB_TRAJ_TOKENS)
        self.log = write(
            os.path.join(self.tmp.name, "scoring.log"),
            "fixture-clean-pass PASS\n"
            "fixture-context-overflow FAIL\n"
            "fixture-git-commit-empty-diff FAIL\n")

    def test_clean_run_over_fixtures(self):
        code, stdout, stderr = run_main([
            "--log", self.log, "--trajectories", FIXTURES,
            "--traj-tokens-path", self.stub])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            stdout,
            "task,arm,vault_pass,tokens\n"
            "fixture-clean-pass,K,pass,4740\n"
            "fixture-context-overflow,K,fail,122750\n"
            "fixture-git-commit-empty-diff,K,fail,4080\n")
        self.assertIn("wrote 3 rows for arm K", stderr)

    def test_arm_flag_and_output_file(self):
        output = os.path.join(self.tmp.name, "results.csv")
        code, stdout, _ = run_main([
            "--log", self.log, "--trajectories", FIXTURES,
            "--traj-tokens-path", self.stub,
            "--arm", "frontier", "-o", output])
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "")
        with open(output, encoding="utf-8") as handle:
            self.assertIn("fixture-clean-pass,frontier,pass,4740",
                          handle.read())

    def test_append_second_arm_and_refuse_duplicate(self):
        output = os.path.join(self.tmp.name, "results.csv")
        argv = ["--log", self.log, "--trajectories", FIXTURES,
                "--traj-tokens-path", self.stub, "-o", output]
        self.assertEqual(run_main(argv)[0], 0)
        code, _, stderr = run_main(argv + ["--arm", "A", "--append"])
        self.assertEqual(code, 0, stderr)
        with open(output, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        self.assertEqual(len(lines), 7)  # Header plus two arms.
        self.assertEqual(lines.count("task,arm,vault_pass,tokens"), 1)
        code, _, stderr = run_main(argv + ["--append"])
        self.assertEqual(code, 2)
        self.assertIn("already has rows", stderr)

    def test_incomplete_data_writes_csv_and_exits_1(self):
        log = write(os.path.join(self.tmp.name, "partial.log"),
                    "fixture-clean-pass PASS\nmissing-task FAIL\n")
        code, stdout, stderr = run_main([
            "--log", log, "--trajectories", FIXTURES,
            "--traj-tokens-path", self.stub])
        self.assertEqual(code, 1)
        self.assertIn("missing-task,K,fail,\n", stdout)
        self.assertIn("fixture-context-overflow,K,,122750\n", stdout)
        self.assertIn("warning:", stderr)

    def test_malformed_log_warns_unless_strict(self):
        log = write(os.path.join(self.tmp.name, "bad.log"),
                    "t1 PASS\ngarbage line here\n")
        code, stdout, _ = run_main(["--log", log])
        self.assertEqual(code, 1)
        self.assertIn("t1,K,pass,\n", stdout)
        code, stdout, stderr = run_main(["--log", log, "--strict"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("malformed", stderr)

    def test_no_tokens_flag(self):
        code, stdout, stderr = run_main([
            "--log", self.log, "--trajectories", FIXTURES,
            "--no-tokens"])
        self.assertEqual(code, 1)
        self.assertIn("fixture-clean-pass,K,pass,\n", stdout)
        self.assertIn("--no-tokens", stderr)

    def test_fatal_inputs_exit_2(self):
        cases = [
            [],  # Neither --log nor --trajectories.
            ["--log", os.path.join(self.tmp.name, "nope.log")],
            ["--trajectories", os.path.join(self.tmp.name, "nope")],
            ["--log", self.log, "--trajectories", FIXTURES,
             "--traj-tokens-path",
             os.path.join(self.tmp.name, "nope.py")],
            ["--append"],  # Append without an output file.
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, stdout, stderr = run_main(argv)
                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertIn("error:", stderr)

    def test_conflicting_log_and_empty_inputs_exit_2(self):
        conflict = write(os.path.join(self.tmp.name, "conflict.log"),
                         "t1 PASS\nt1 FAIL\n")
        self.assertEqual(run_main(["--log", conflict])[0], 2)
        empty = write(os.path.join(self.tmp.name, "empty.log"), "#\n")
        code, _, stderr = run_main(["--log", empty])
        self.assertEqual(code, 2)
        self.assertIn("no tasks", stderr)


class FixturesTest(unittest.TestCase):
    def load(self, name):
        with open(os.path.join(FIXTURES, name),
                  encoding="utf-8") as handle:
            return json.load(handle)

    def commands(self, data):
        return [action["command"]
                for message in data["messages"]
                if message["role"] == "assistant"
                for action in message["extra"]["actions"]]


    def observations(self, data):
        # User messages after the first are observation JSON.
        users = [m for m in data["messages"] if m["role"] == "user"]
        return [json.loads(m["content"]) for m in users[1:]]

    def test_all_three_are_marked_modeled(self):
        for name in ("fixture-clean-pass.json",
                     "fixture-context-overflow.json",
                     "fixture-git-commit-empty-diff.json"):
            with self.subTest(name=name):
                data = self.load(name)
                self.assertTrue(data["_fixture"]["modeled"])
                self.assertFalse(data["_fixture"]["real_capture"])
                self.assertIn("not a real capture",
                              data["_fixture"]["note"])
                self.assertEqual(data["info"]["instance_id"],
                                 name[:-len(".json")])
                for message in data["messages"]:
                    if message["role"] == "assistant":
                        usage = message["extra"]["response"]["usage"]
                        self.assertEqual(
                            usage["total_tokens"],
                            usage["prompt_tokens"]
                            + usage["completion_tokens"])

    def test_clean_pass_submits_a_patch(self):
        data = self.load("fixture-clean-pass.json")
        self.assertIn("diff --git", data["info"]["submission"])
        self.assertIn("echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
                      self.commands(data))

    def test_context_overflow_never_submits(self):
        data = self.load("fixture-context-overflow.json")
        self.assertEqual(data["info"]["submission"], "")
        self.assertIn("context length", data["info"]["error"])
        self.assertNotIn("echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
                         self.commands(data))
        observations = self.observations(data)
        self.assertTrue(all(o["warning"] == "Output too long."
                            for o in observations))

    def test_git_commit_then_empty_diff_submits_nothing(self):
        data = self.load("fixture-git-commit-empty-diff.json")
        self.assertEqual(data["info"]["submission"], "")
        commands = self.commands(data)
        self.assertTrue(any("git commit" in c for c in commands))
        self.assertTrue(any("git diff" in c for c in commands))
        observations = self.observations(data)
        self.assertEqual(observations[1]["output"], "")

    def test_no_em_or_en_dashes_anywhere(self):
        paths = [os.path.join(HERE, "results_csv_builder.py"),
                 os.path.join(FIXTURES, "README.md")]
        paths += [os.path.join(FIXTURES, name)
                  for name in os.listdir(FIXTURES)]
        for path in paths:
            with self.subTest(path=path):
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                self.assertNotIn("\u2014", text)
                self.assertNotIn("\u2013", text)


@unittest.skipUnless(os.path.isfile(REAL_TRAJ_TOKENS),
                     "real traj_tokens.py not in this workspace layout")
class RealTrajTokensIntegrationTest(unittest.TestCase):
    def test_real_summarize_over_fixtures(self):
        module = builder.load_traj_tokens(REAL_TRAJ_TOKENS)
        for task, total in FIXTURE_TOTALS.items():
            with open(os.path.join(FIXTURES, task + ".json"),
                      encoding="utf-8") as handle:
                summary = module.summarize(json.load(handle))
            self.assertEqual(summary["total_tokens"], total)
            self.assertEqual(summary["steps_with_usage"],
                             summary["assistant_steps"])

    def test_cli_with_real_traj_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = write(os.path.join(tmp, "scoring.log"),
                        "fixture-clean-pass PASS\n")
            code, stdout, stderr = run_main([
                "--log", log, "--trajectories", FIXTURES,
                "--traj-tokens-path", REAL_TRAJ_TOKENS])
        # The other two fixtures have no log line, so exit 1.
        self.assertEqual(code, 1, stderr)
        self.assertIn("fixture-clean-pass,K,pass,4740\n", stdout)


if __name__ == "__main__":
    unittest.main()
