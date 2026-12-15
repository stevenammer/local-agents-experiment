"""Tests for first_edit_detector.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import first_edit_detector as tool


def traj(steps):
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
    return {"messages": messages}


def kinds(command, prefix=None):
    return tool.scan_command(command, prefix)


class TestDirectPatterns(unittest.TestCase):
    def test_sed_in_place(self):
        self.assertEqual(
            kinds("sed -i 's/old/new/' src/widget.py"),
            [("sed_in_place", "definite")])

    def test_sed_without_i_is_not_edit(self):
        self.assertEqual(kinds("sed -n '1,5p' src/widget.py"), [])

    def test_sed_on_tmp_only_is_ignored(self):
        self.assertEqual(kinds("sed -i 's/a/b/' /tmp/scratch.py"),
                         [])

    def test_redirect_and_append(self):
        self.assertIn(("redirect", "definite"),
                      kinds("echo fixed > src/widget.py"))
        self.assertIn(("redirect", "definite"),
                      kinds("echo more >> src/widget.py"))

    def test_quoted_redirect_target_counts(self):
        self.assertIn(("redirect", "definite"),
                      kinds('echo x > "src/widget.py"'))

    def test_tee_to_file(self):
        self.assertEqual(kinds("cat fix.py | tee src/widget.py"),
                         [("tee", "definite")])

    def test_patch_and_git_apply(self):
        self.assertEqual(kinds("patch -p1 < fix.diff"),
                         [("patch", "definite")])
        self.assertEqual(kinds("git apply fix.diff"),
                         [("git_apply", "definite")])

    def test_patch_dry_run_and_apply_check_excluded(self):
        self.assertEqual(kinds("patch --dry-run -p1 < fix.diff"),
                         [])
        self.assertEqual(kinds("git apply --check fix.diff"), [])
        self.assertEqual(kinds("git apply --stat fix.diff"), [])

    def test_cp_mv_rm(self):
        self.assertEqual(kinds("cp /tmp/fix.py src/widget.py"),
                         [("cp", "definite")])
        self.assertEqual(kinds("cp src/widget.py /tmp/backup.py"),
                         [])
        self.assertEqual(kinds("rm src/widget.py"),
                         [("rm", "definite")])

    def test_heredoc_write_counts_body_ignored(self):
        command = ("cat > src/widget.py <<'PY'\n"
                   "x = 'a > b'\n"
                   "PY")
        self.assertEqual(kinds(command),
                         [("redirect", "definite")])

    def test_git_tree_change(self):
        self.assertEqual(kinds("git checkout -- src/widget.py"),
                         [("git_tree_change", "definite")])


class TestFalsePositives(unittest.TestCase):
    def test_tmp_and_dev_redirects_ignored(self):
        for command in ("echo x > /tmp/out.txt",
                        "make > /dev/null",
                        "pytest > /tmp/log.txt 2>&1"):
            self.assertEqual(kinds(command), [], command)

    def test_fd_duplication_ignored(self):
        self.assertEqual(kinds("pytest 2>&1 | tail -5"), [])
        self.assertEqual(kinds("echo oops >&2"), [])

    def test_numbered_fd_redirect_ignored(self):
        self.assertEqual(kinds("pytest 2> errors.txt"), [])

    def test_quoted_text_is_not_a_command(self):
        self.assertEqual(
            kinds("echo 'sed -i s/a/b/ src/widget.py'"), [])
        self.assertEqual(kinds('grep -rn "a > b" src/'), [])

    def test_mentioning_patch_is_not_patch(self):
        self.assertEqual(kinds("cat patch.txt"), [])
        self.assertEqual(kinds("ls patch"), [])

    def test_herestring_and_process_substitution(self):
        self.assertEqual(kinds("grep x <<< 'hello'"), [])
        self.assertEqual(kinds("diff <(ls a) <(ls b)"), [])

    def test_worktree_prefix_reclaims_tmp(self):
        command = "echo x > /tmp/repo/src/widget.py"
        self.assertEqual(kinds(command), [])
        self.assertEqual(kinds(command, "/tmp/repo"),
                         [("redirect", "definite")])

    def test_absolute_and_variable_targets_are_possible(self):
        self.assertEqual(kinds("echo x > /home/someone/widget.py"),
                         [("redirect", "possible")])
        self.assertEqual(kinds("echo x > $TARGET"),
                         [("redirect", "possible")])


class TestDetect(unittest.TestCase):
    def test_first_edit_step_and_fraction(self):
        data = traj([
            ("ls", "files"),
            ("cat src/widget.py", "code"),
            ("sed -i 's/old/new/' src/widget.py", ""),
            ("git diff --stat", " src/widget.py | 2 +-"),
        ])
        result = tool.detect(data)
        self.assertEqual(result["verdict"], "edit_found")
        self.assertEqual(result["first_edit_step"], 3)
        self.assertEqual(result["steps_before_first_edit"], 2)
        self.assertAlmostEqual(
            result["fraction_before_first_edit"], 0.5)

    def test_no_edit_is_explicit(self):
        data = traj([
            ("ls", "files"),
            ("python -m pytest", "1 passed"),
            ("git diff --stat", ""),
        ])
        result = tool.detect(data)
        self.assertEqual(result["verdict"], "no_edit_found")
        self.assertIsNone(result["first_edit_step"])
        self.assertIn("no edit found",
                      tool.format_line("traj1", result))

    def test_diff_evidence_without_direct_edit(self):
        data = traj([
            ("git diff --stat", ""),
            ("python fix.py", "done"),
            ("git diff --stat", " src/widget.py | 2 +-"),
        ])
        result = tool.detect(data)
        self.assertEqual(result["verdict"],
                         "no_direct_edit_diff_evidence")
        self.assertEqual(result["first_diff_evidence_step"], 3)
        self.assertEqual(
            result["last_clean_diff_step_before_evidence"], 1)
        self.assertIn("at or before",
                      tool.format_line("traj1", result))

    def test_diff_evidence_before_direct_edit_flagged(self):
        data = traj([
            ("python fix.py", "done"),
            ("git status --porcelain", " M src/widget.py"),
            ("sed -i 's/a/b/' src/widget.py", ""),
        ])
        result = tool.detect(data)
        self.assertEqual(result["first_edit_step"], 3)
        self.assertTrue(result["diff_evidence_before_first_edit"])
        self.assertIn("predates",
                      tool.format_line("traj1", result))

    def test_possible_only(self):
        data = traj([("ls", "files"),
                     ("vim src/widget.py", "")])
        result = tool.detect(data)
        self.assertEqual(result["verdict"], "possible_edit_only")
        self.assertEqual(result["first_possible_edit_step"], 2)

    def test_possible_before_definite_reported(self):
        data = traj([
            ("echo x > /home/someone/widget.py", ""),
            ("sed -i 's/a/b/' src/widget.py", ""),
        ])
        result = tool.detect(data)
        self.assertEqual(result["first_edit_step"], 2)
        self.assertIn("possible edit at step 1",
                      tool.format_line("traj1", result))

    def test_empty_trajectory_raises(self):
        with self.assertRaises(ValueError):
            tool.detect({"messages": [
                {"role": "user", "content": "prompt"}]})

    def test_tool_calls_shape(self):
        data = {"messages": [
            {"role": "assistant", "content": "",
             "tool_calls": [{"function": {
                 "arguments": json.dumps(
                     {"command": "echo x > src/widget.py"})}}]},
        ]}
        self.assertEqual(tool.detect(data)["first_edit_step"], 1)


class TestMain(unittest.TestCase):
    def write_traj(self, directory, name, data):
        path = Path(directory) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            edited = self.write_traj(tmp, "edited.json", traj([
                ("echo x > src/widget.py", "")]))
            clean = self.write_traj(tmp, "clean.json", traj([
                ("ls", "files")]))
            self.assertEqual(tool.main([edited]), 0)
            self.assertEqual(tool.main([edited, clean]), 1)
            self.assertEqual(tool.main([edited, "--json"]), 0)
            self.assertEqual(
                tool.main([str(Path(tmp) / "missing.json")]), 2)
            self.assertEqual(
                tool.main([edited,
                           str(Path(tmp) / "missing.json")]), 2)


if __name__ == "__main__":
    unittest.main()
