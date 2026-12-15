"""Tests for must_edit_checker.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import must_edit_checker as tool

SENTINEL = tool.SENTINEL
STAT_SRC = " src/widget.py | 4 ++--\n 1 file changed, 2 insertions(+)\n"
STAT_TEST = " tests/test_widget.py | 2 +-\n 1 file changed\n"
PATCH_SRC = ("diff --git a/src/widget.py b/src/widget.py\n"
             "--- a/src/widget.py\n+++ b/src/widget.py\n"
             "@@ -1 +1 @@\n-old\n+new\n")
PATCH_TEST = ("diff --git a/tests/test_widget.py "
              "b/tests/test_widget.py\n"
              "--- a/tests/test_widget.py\n"
              "+++ b/tests/test_widget.py\n")


def traj(steps, exit_status=None, info_extra=None):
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
    info = dict(info_extra or {})
    if exit_status is not None:
        info["exit_status"] = exit_status
    if info:
        data["info"] = info
    return data


def submit_step(patch=PATCH_SRC):
    return (f"echo {SENTINEL}", SENTINEL + "\n" + patch)


class TestVerdicts(unittest.TestCase):
    def test_clean_must_edit_ok(self):
        data = traj([
            ("ls", "files"),
            ("git diff --stat", STAT_SRC),
            submit_step(),
        ], exit_status="Submitted")
        result = tool.check(data)
        self.assertEqual(result["verdict"], "must_edit_ok")
        self.assertEqual(result["diff_stat_before_submit"], "yes")
        self.assertEqual(result["last_stat_non_test"], "yes")
        self.assertEqual(result["patch_non_test"], "yes")
        self.assertEqual(result["last_stat_step"], 2)
        self.assertEqual(result["patch_source"], "sentinel_output")

    def test_empty_patch_is_definite_no(self):
        data = traj([
            ("git diff --stat", ""),
            submit_step(patch=""),
        ], exit_status="Submitted")
        result = tool.check(data)
        self.assertEqual(result["verdict"],
                         "patch_test_only_or_empty")
        self.assertEqual(result["last_stat_non_test"], "no")
        self.assertEqual(result["last_stat_files"], 0)
        self.assertTrue(result["patch_empty"])

    def test_test_only_stat_and_patch(self):
        data = traj([
            ("git diff --stat", STAT_TEST),
            submit_step(patch=PATCH_TEST),
        ])
        result = tool.check(data)
        self.assertEqual(result["last_stat_non_test"], "no")
        self.assertEqual(result["patch_non_test"], "no")
        self.assertFalse(result["patch_empty"])

    def test_patch_ok_but_no_stat_shown(self):
        data = traj([("ls", "files"), submit_step()])
        result = tool.check(data)
        self.assertEqual(result["diff_stat_before_submit"], "no")
        self.assertEqual(result["verdict"],
                         "patch_non_test_stat_missing")

    def test_last_stat_governs_any_stat_reported(self):
        data = traj([
            ("git diff --stat", STAT_SRC),
            ("git diff --stat", STAT_TEST),
            submit_step(),
        ])
        result = tool.check(data)
        self.assertEqual(result["last_stat_non_test"], "no")
        self.assertEqual(result["any_stat_non_test"], "yes")
        self.assertEqual(result["verdict"],
                         "patch_non_test_stat_missing")

    def test_stat_after_submit_does_not_count(self):
        data = traj([
            submit_step(),
            ("git diff --stat", STAT_SRC),
        ])
        result = tool.check(data)
        self.assertEqual(result["diff_stat_before_submit"], "no")
        self.assertEqual(result["diff_stat_seen_anywhere"], 1)

    def test_no_submit_means_before_submit_unknown(self):
        data = traj([
            ("git diff --stat", STAT_SRC),
            ("ls", "files"),
        ], exit_status="Timeout")
        result = tool.check(data)
        self.assertFalse(result["submitted"])
        self.assertEqual(result["diff_stat_before_submit"],
                         "unknown")
        self.assertEqual(result["diff_stat_seen_anywhere"], 1)
        self.assertEqual(result["patch_non_test"], "unknown")
        self.assertEqual(result["verdict"], "unknown_patch")

    def test_same_step_stat_before_sentinel_counts(self):
        data = traj([
            (f"git diff --stat && echo {SENTINEL}",
             STAT_SRC + SENTINEL + "\n" + PATCH_SRC),
        ])
        result = tool.check(data)
        # Sentinel is not the first output line, so submit
        # evidence is the command; order inside it is provable.
        self.assertEqual(result["submit_evidence"],
                         "sentinel_command")
        self.assertEqual(result["diff_stat_before_submit"], "yes")
        self.assertEqual(result["last_stat_non_test"], "yes")

    def test_same_step_stat_unordered_flagged(self):
        data = traj([
            ("ls", "files"),
            ("git diff --stat", STAT_SRC),
        ], exit_status="Submitted")
        # Exit status alone, no sentinel: info_only, stat counts
        # and the evidence label says why.
        result = tool.check(data)
        self.assertEqual(result["submit_evidence"], "info_only")
        self.assertEqual(result["diff_stat_before_submit"], "yes")


class TestUnknowns(unittest.TestCase):
    def test_missing_observation_is_unknown(self):
        data = traj([
            ("git diff --stat", None),
            submit_step(),
        ])
        result = tool.check(data)
        self.assertEqual(result["last_stat_non_test"], "unknown")
        self.assertEqual(result["verdict"],
                         "patch_non_test_stat_unknown")

    def test_error_output_is_unknown_not_empty(self):
        data = traj([
            ("git diff --stat", "fatal: not a git repository"),
            submit_step(),
        ])
        result = tool.check(data)
        self.assertEqual(result["last_stat_non_test"], "unknown")

    def test_summary_only_output_is_unknown(self):
        data = traj([
            ("git diff --stat", " 2 files changed, 3 insertions\n"),
            submit_step(),
        ])
        self.assertEqual(tool.check(data)["last_stat_non_test"],
                         "unknown")

    def test_no_patch_source_is_unknown(self):
        data = traj([
            ("git diff --stat", STAT_SRC),
            (f"echo {SENTINEL}", None),
        ], exit_status="Submitted")
        result = tool.check(data)
        self.assertEqual(result["patch_source"], "none")
        self.assertEqual(result["patch_non_test"], "unknown")

    def test_unparseable_patch_is_unknown(self):
        data = traj([submit_step(patch="some prose, no diff")])
        result = tool.check(data)
        self.assertEqual(result["patch_non_test"], "unknown")
        self.assertFalse(result["patch_empty"])

    def test_patch_field_beats_sentinel_output(self):
        data = traj([submit_step(patch=PATCH_TEST)],
                    info_extra={"model_patch": PATCH_SRC})
        result = tool.check(data)
        self.assertEqual(result["patch_source"], "info.model_patch")
        self.assertEqual(result["patch_non_test"], "yes")

    def test_empty_patch_field_is_definite(self):
        data = traj([submit_step(patch=PATCH_SRC)],
                    info_extra={"model_patch": ""})
        result = tool.check(data)
        self.assertEqual(result["patch_non_test"], "no")
        self.assertTrue(result["patch_empty"])

    def test_non_text_patch_field_is_unknown(self):
        data = traj([submit_step()],
                    info_extra={"model_patch": 42})
        self.assertEqual(tool.check(data)["patch_non_test"],
                         "unknown")

    def test_failed_submit_attempt_not_the_submit(self):
        failed = json.dumps(
            {"output": SENTINEL + "\n", "returncode": 1})
        data = traj([
            (f"echo {SENTINEL} && false", failed),
            ("git diff --stat", STAT_SRC),
            submit_step(),
        ])
        result = tool.check(data)
        self.assertEqual(result["submit_step"], 3)
        self.assertEqual(result["diff_stat_before_submit"], "yes")


class TestClassification(unittest.TestCase):
    def test_test_path_shapes(self):
        for path in ("tests/test_widget.py", "src/widget_test.py",
                     "src/widget.test.ts", "spec/widget_spec.rb",
                     "src/WidgetTest.java", "conftest.py",
                     "pkg/__tests__/widget.js"):
            self.assertTrue(tool.is_test_path(path), path)

    def test_non_test_path_shapes(self):
        for path in ("src/widget.py", "README.md",
                      "src/contest.py", "src/latest.py",
                      "config/settings.yaml"):
            self.assertFalse(tool.is_test_path(path), path)

    def test_stat_rename_both_sides_count(self):
        output = " src/{old.py => new.py} | 2 +-\n"
        data = traj([("git diff --stat", output), submit_step()])
        result = tool.check(data)
        self.assertEqual(result["last_stat_files"], 2)
        self.assertEqual(result["last_stat_non_test"], "yes")

    def test_stat_binary_line(self):
        output = " assets/logo.png | Bin 0 -> 123 bytes\n"
        data = traj([("git diff --stat", output), submit_step()])
        self.assertEqual(tool.check(data)["last_stat_non_test"],
                         "yes")

    def test_patch_new_and_deleted_files(self):
        patch = ("diff --git a/src/new.py b/src/new.py\n"
                 "--- /dev/null\n+++ b/src/new.py\n"
                 "diff --git a/src/old.py b/src/old.py\n"
                 "--- a/src/old.py\n+++ /dev/null\n")
        data = traj([submit_step(patch=patch)])
        result = tool.check(data)
        self.assertEqual(result["patch_files"], 2)
        self.assertEqual(result["patch_non_test"], "yes")

    def test_cached_stat_counts(self):
        data = traj([("git diff --cached --stat", STAT_SRC),
                     submit_step()])
        self.assertEqual(
            tool.check(data)["diff_stat_before_submit"], "yes")

    def test_plain_diff_is_not_stat(self):
        data = traj([("git diff", PATCH_SRC), submit_step()])
        self.assertEqual(
            tool.check(data)["diff_stat_before_submit"], "no")


class TestMain(unittest.TestCase):
    def write_traj(self, directory, name, data):
        path = Path(directory) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok = self.write_traj(tmp, "ok.json", traj([
                ("git diff --stat", STAT_SRC), submit_step()]))
            bad = self.write_traj(tmp, "bad.json", traj([
                submit_step(patch="")]))
            self.assertEqual(tool.main([ok]), 0)
            self.assertEqual(tool.main([ok, bad]), 1)
            self.assertEqual(tool.main([ok, "--json"]), 0)
            self.assertEqual(
                tool.main([str(Path(tmp) / "missing.json")]), 2)
            # A readable file still gets its line next to a bad one.
            self.assertEqual(
                tool.main([ok, str(Path(tmp) / "missing.json")]),
                2)

    def test_line_hides_paths_by_default(self):
        result = tool.check(traj([
            ("git diff --stat", STAT_SRC), submit_step()]))
        line = tool.format_line("traj1", result)
        self.assertNotIn("widget", line)
        self.assertIn("widget",
                      tool.format_line("traj1", result,
                                       show_paths=True))

    def test_bad_shape_raises(self):
        with self.assertRaises(ValueError):
            tool.check({"nope": 1})


if __name__ == "__main__":
    unittest.main()
