"""Tests for patch_apply_check.py. Run: python3 -m unittest."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import patch_apply_check as tool


def git(directory, *args):
    subprocess.run(["git", "-C", str(directory), *args],
                   check=True, capture_output=True, text=True)


class PatchApplyCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "Test")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "foo.py").write_text("x = 1\n")
        (self.repo / "README.md").write_text("hi\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "init")

    def make_patch(self, change):
        change()
        result = subprocess.run(
            ["git", "-C", str(self.repo), "diff"],
            check=True, capture_output=True, text=True)
        git(self.repo, "checkout", "--", ".")
        patch = Path(self.tmp.name) / "change.patch"
        patch.write_text(result.stdout)
        return patch

    def test_clean_patch_applies_and_names_file(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        report = tool.check(patch, self.repo)
        self.assertTrue(report["applies"])
        self.assertEqual(report["files"], ["src/foo.py"])
        self.assertIsNone(report["outside_allowed"])
        self.assertEqual(tool.main([str(patch), str(self.repo)]), 0)

    def test_conflicting_patch_does_not_apply(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        (self.repo / "src" / "foo.py").write_text("x = 99\n")
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])
        self.assertEqual(report["files"], ["src/foo.py"])
        self.assertEqual(tool.main([str(patch), str(self.repo)]), 1)

    def test_allowed_list_exact_and_directory_prefix(self):
        def change():
            (self.repo / "src" / "foo.py").write_text("x = 2\n")
            (self.repo / "README.md").write_text("bye\n")
        patch = self.make_patch(change)
        report = tool.check(patch, self.repo,
                            ["src/", "README.md"])
        self.assertEqual(report["outside_allowed"], [])
        report = tool.check(patch, self.repo, ["src"])
        self.assertEqual(report["outside_allowed"], ["README.md"])
        self.assertEqual(
            tool.main([str(patch), str(self.repo),
                       "--allow", "src"]), 1)

    def test_allowed_glob(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        self.assertEqual(
            tool.check(patch, self.repo,
                       ["src/*.py"])["outside_allowed"], [])
        self.assertEqual(
            tool.check(patch, self.repo,
                       ["docs/*.py"])["outside_allowed"],
            ["src/foo.py"])

    def test_allow_file(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        allow = Path(self.tmp.name) / "allowed.txt"
        allow.write_text("# comment\n\nsrc/foo.py\n")
        self.assertEqual(
            tool.main([str(patch), str(self.repo),
                       "--allow-file", str(allow)]), 0)

    def test_empty_patch_does_not_apply(self):
        patch = Path(self.tmp.name) / "empty.patch"
        patch.write_text("")
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])
        self.assertEqual(report["files"], [])

    def test_garbage_patch_names_no_files(self):
        patch = Path(self.tmp.name) / "junk.patch"
        patch.write_text("not a patch at all\n")
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])
        self.assertEqual(report["files"], [])

    def test_headers_fallback_parses_new_and_deleted(self):
        text = ("diff --git a/new.py b/new.py\n"
                "--- /dev/null\n+++ b/new.py\n"
                "diff --git a/old.py b/old.py\n"
                "--- a/old.py\n+++ /dev/null\n")
        self.assertEqual(tool.files_from_headers(text),
                         ["new.py", "old.py"])

    def test_missing_inputs_exit_2(self):
        self.assertEqual(
            tool.main(["/nope.patch", str(self.repo)]), 2)
        patch = Path(self.tmp.name) / "x.patch"
        patch.write_text("")
        self.assertEqual(tool.main([str(patch), "/nope-dir"]), 2)

    def test_check_does_not_modify_tree(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        tool.check(patch, self.repo)
        self.assertEqual(
            (self.repo / "src" / "foo.py").read_text(), "x = 1\n")


if __name__ == "__main__":
    unittest.main()
