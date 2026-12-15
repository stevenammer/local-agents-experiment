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



class TestQueue12Shapes(unittest.TestCase):
    # Reuse the fixture without re-running the base tests.
    setUp = PatchApplyCheckTests.setUp
    make_patch = PatchApplyCheckTests.make_patch

    """Sanitized patch shapes from doc 36 plus the review.

    Real batch patches are NOT OPENED. Shapes only: empty,
    about 900 bytes, about 6800 bytes, whitespace only.
    """

    def sized_patch(self, target_bytes):
        """A new-file patch of exactly target_bytes that applies."""
        header = ("diff --git a/big.py b/big.py\n"
                  "new file mode 100644\n"
                  "--- /dev/null\n"
                  "+++ b/big.py\n")
        # One pad line whose length absorbs the remainder, plus
        # filler lines of 50 chars. Solve for the pad length.
        filler = "+" + "x" * 48 + "\n"
        for count in range(1, 10000):
            hunk = f"@@ -0,0 +1,{count} @@\n"
            fixed = len(header) + len(hunk) \
                + len(filler) * (count - 1)
            pad = target_bytes - fixed
            # Pad line is "+" + text + newline, at least 2 chars.
            if 2 <= pad <= 200:
                text = header + hunk + filler * (count - 1) \
                    + "+" + "y" * (pad - 2) + "\n"
                assert len(text.encode()) == target_bytes
                patch = Path(self.tmp.name) / "sized.patch"
                patch.write_text(text)
                return patch
        raise AssertionError("can't size the patch")

    def test_900_byte_patch_shape(self):
        patch = self.sized_patch(900)
        self.assertEqual(patch.stat().st_size, 900)
        report = tool.check(patch, self.repo)
        self.assertTrue(report["applies"])
        self.assertEqual(report["files"], ["big.py"])
        self.assertEqual(tool.main([str(patch), str(self.repo)]), 0)

    def test_6800_byte_patch_shape(self):
        patch = self.sized_patch(6800)
        self.assertEqual(patch.stat().st_size, 6800)
        report = tool.check(patch, self.repo, ["big.py"])
        self.assertTrue(report["applies"])
        self.assertEqual(report["outside_allowed"], [])
        report = tool.check(patch, self.repo, ["src/"])
        self.assertEqual(report["outside_allowed"], ["big.py"])
        self.assertEqual(
            tool.main([str(patch), str(self.repo),
                       "--allow", "src/"]), 1)

    def test_empty_patch_main_exit_1(self):
        patch = Path(self.tmp.name) / "empty.patch"
        patch.write_text("")
        self.assertEqual(tool.main([str(patch), str(self.repo)]), 1)

    def test_whitespace_only_patch_does_not_apply(self):
        patch = Path(self.tmp.name) / "ws.patch"
        patch.write_text("   \n\n\t\n")
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])
        self.assertEqual(report["files"], [])
        self.assertEqual(tool.main([str(patch), str(self.repo)]), 1)

    def test_headers_paths_with_spaces(self):
        text = ("diff --git a/sp ace.py b/sp ace.py\n"
                "--- a/sp ace.py\t\n"
                "+++ b/sp ace.py\t\n")
        self.assertEqual(tool.files_from_headers(text),
                         ["sp ace.py"])

    def test_headers_quoted_paths(self):
        text = ('diff --git "a/sp ace.py" "b/sp ace.py"\n'
                '--- "a/sp ace.py"\n'
                '+++ "b/sp ace.py"\n')
        self.assertEqual(tool.files_from_headers(text),
                         ["sp ace.py"])

    def test_hunk_body_cannot_invent_a_file(self):
        text = ("diff --git a/foo.py b/foo.py\n"
                "--- a/foo.py\n"
                "+++ b/foo.py\n"
                "@@ -1,2 +1,1 @@\n"
                " keep\n"
                "--- a/fake.py\n"
                "diff --git a/bar.py b/bar.py\n"
                "--- a/bar.py\n"
                "+++ b/bar.py\n")
        self.assertEqual(tool.files_from_headers(text),
                         ["foo.py", "bar.py"])

    def test_rename_names_both_ends(self):
        (self.repo / "src" / "foo.py").write_text("x = 1\n" * 20)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "grow")
        git(self.repo, "mv", "src/foo.py", "src/bar.py")
        result = subprocess.run(
            ["git", "-C", str(self.repo), "diff", "--cached", "-M"],
            check=True, capture_output=True, text=True)
        git(self.repo, "reset", "-q", "--hard", "HEAD")
        patch = Path(self.tmp.name) / "rename.patch"
        patch.write_text(result.stdout)
        report = tool.check(patch, self.repo, ["src/bar.py"])
        self.assertTrue(report["applies"])
        self.assertEqual(sorted(report["files"]),
                         ["src/bar.py", "src/foo.py"])
        self.assertEqual(report["outside_allowed"], ["src/foo.py"])

    def test_allowed_dot_slash_prefix(self):
        self.assertTrue(tool.is_allowed("src/foo.py",
                                        ["./src/foo.py"]))
        self.assertTrue(tool.is_allowed("src/foo.py", ["./src"]))

    def test_empty_allowed_list_is_bad_input(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        self.assertEqual(
            tool.main([str(patch), str(self.repo),
                       "--allow", ""]), 2)
        allow = Path(self.tmp.name) / "allowed.txt"
        allow.write_text("# only comments\n\n")
        self.assertEqual(
            tool.main([str(patch), str(self.repo),
                       "--allow-file", str(allow)]), 2)

    def test_traversal_patch_does_not_apply(self):
        patch = Path(self.tmp.name) / "evil.patch"
        patch.write_text(
            "diff --git a/../outside.py b/../outside.py\n"
            "new file mode 100644\n"
            "--- /dev/null\n"
            "+++ b/../outside.py\n"
            "@@ -0,0 +1 @@\n"
            "+x = 1\n")
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])

    def test_crlf_patch_does_not_apply(self):
        patch = self.make_patch(
            lambda: (self.repo / "src" / "foo.py")
            .write_text("x = 2\n"))
        patch.write_bytes(
            patch.read_bytes().replace(b"\n", b"\r\n"))
        report = tool.check(patch, self.repo)
        self.assertFalse(report["applies"])
        self.assertEqual(report["files"], ["src/foo.py"])

    def test_report_escapes_newline_in_filename(self):
        report = {"applies": True, "files": ["a.py\nFAKE: yes"],
                  "allowed_checked": False,
                  "outside_allowed": None, "detail": ""}
        text = tool.format_report(report)
        self.assertNotIn("\nFAKE", text)
        self.assertIn("\\x0a", text)

    def test_numstat_rename_arrow_forms(self):
        self.assertEqual(
            tool._numstat_paths("src/{old.py => new.py}"),
            ["src/old.py", "src/new.py"])
        self.assertEqual(
            tool._numstat_paths("old.py => new.py"),
            ["old.py", "new.py"])

if __name__ == "__main__":
    unittest.main()
