#!/usr/bin/env python3
"""Tests for patch_cleaner.py. Made-up repos and files only."""

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_cleaner as pc

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "patch_cleaner.py")


def modify(path, old="old line", new="new line"):
    return (f"diff --git a/{path} b/{path}\n"
            f"index 1111111..2222222 100644\n"
            f"--- a/{path}\n+++ b/{path}\n"
            f"@@ -1 +1 @@\n-{old}\n+{new}\n")


def new_file(path, lines=("hello",)):
    body = "".join(f"+{line}\n" for line in lines)
    return (f"diff --git a/{path} b/{path}\n"
            f"new file mode 100644\nindex 0000000..1111111\n"
            f"--- /dev/null\n+++ b/{path}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n{body}")


def delete_file(path):
    return (f"diff --git a/{path} b/{path}\n"
            f"deleted file mode 100644\nindex 1111111..0000000\n"
            f"--- a/{path}\n+++ /dev/null\n"
            f"@@ -1 +0,0 @@\n-gone\n")


def rename(old, new):
    return (f"diff --git a/{old} b/{new}\n"
            f"similarity index 100%\nrename from {old}\nrename to {new}\n")


def run_cli(args, text):
    return subprocess.run([sys.executable, SCRIPT] + args, input=text,
                          capture_output=True, text=True, timeout=30)


class CleanTests(unittest.TestCase):
    def test_lockfile_removed_edit_file_kept(self):
        diff = modify("src/app.js") + modify("package-lock.json")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, modify("src/app.js"))
        self.assertEqual(kept, ["src/app.js"])
        self.assertEqual(removed, ["package-lock.json"])
        self.assertEqual(warned, [])

    def test_all_lockfiles_removed_in_any_directory(self):
        for name in ("package-lock.json", "yarn.lock",
                     "pnpm-lock.yaml", "poetry.lock"):
            with self.subTest(name=name):
                diff = modify(f"web/{name}")
                out, kept, removed, _ = pc.clean(diff, ["src/app.js"])
                self.assertEqual((out, kept), ("", []))
                self.assertEqual(removed, [f"web/{name}"])

    def test_lockfile_on_edit_list_is_kept(self):
        diff = modify("package-lock.json")
        out, kept, removed, warned = pc.clean(diff, ["package-lock.json"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned),
                         (["package-lock.json"], [], []))

    def test_backup_names_removed(self):
        for name in ("src/app.js.backup", "src/app.js.bak",
                     "src/app.js.orig", "src/app.js~"):
            with self.subTest(name=name):
                out, kept, removed, _ = pc.clean(modify(name), ["src/app.js"])
                self.assertEqual((out, kept, removed), ("", [], [name]))

    def test_backup_on_edit_list_is_kept(self):
        diff = new_file("src/app.js.backup")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js.backup"])
        self.assertEqual(out, diff)
        self.assertEqual((removed, warned), ([], []))

    def test_new_node_modules_file_removed(self):
        diff = new_file("node_modules/left-pad/index.js")
        out, kept, removed, _ = pc.clean(diff, ["src/app.js"])
        self.assertEqual((out, kept), ("", []))
        self.assertEqual(removed, ["node_modules/left-pad/index.js"])

    def test_modified_node_modules_file_kept_with_warning(self):
        # Only new files under node_modules/ are junk per the spec.
        diff = modify("node_modules/left-pad/index.js")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, diff)
        self.assertEqual(removed, [])
        self.assertEqual(warned, ["node_modules/left-pad/index.js"])

    def test_new_pycache_and_pyc_removed(self):
        for name in ("src/__pycache__/app.cpython-312.pyc", "src/app.pyc",
                     "src/__pycache__/notes.txt"):
            with self.subTest(name=name):
                out, kept, removed, _ = pc.clean(new_file(name), ["src/app.py"])
                self.assertEqual((out, kept, removed), ("", [], [name]))

    def test_modified_pyc_kept_with_warning(self):
        diff = modify("src/app.pyc")
        out, _, removed, warned = pc.clean(diff, ["src/app.py"])
        self.assertEqual(out, diff)
        self.assertEqual((removed, warned), ([], ["src/app.pyc"]))

    def test_non_edit_non_junk_kept_and_warned(self):
        diff = modify("src/app.js") + modify("src/util.js")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, diff)
        self.assertEqual(kept, ["src/app.js", "src/util.js"])
        self.assertEqual((removed, warned), ([], ["src/util.js"]))

    def test_new_regular_file_on_edit_list_kept(self):
        diff = new_file("src/fresh.js", ("one", "two"))
        out, kept, removed, warned = pc.clean(diff, ["src/fresh.js"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned), (["src/fresh.js"], [], []))

    def test_deletion_of_edit_file_kept_lockfile_deletion_removed(self):
        diff = delete_file("src/app.js") + delete_file("yarn.lock")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, delete_file("src/app.js"))
        self.assertEqual((kept, removed, warned),
                         (["src/app.js"], ["yarn.lock"], []))

    def test_deletion_under_node_modules_kept_with_warning(self):
        diff = delete_file("node_modules/left-pad/index.js")
        out, _, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, diff)
        self.assertEqual((removed, warned),
                         ([], ["node_modules/left-pad/index.js"]))

    def test_rename_of_edit_file_kept_without_warning(self):
        diff = rename("src/old.js", "src/new.js")
        out, kept, removed, warned = pc.clean(diff, ["src/old.js"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned), (["src/new.js"], [], []))

    def test_rename_to_backup_name_removed(self):
        diff = rename("src/app.js", "src/app.js.backup")
        out, kept, removed, _ = pc.clean(diff, ["src/other.js"])
        self.assertEqual((out, kept, removed),
                         ("", [], ["src/app.js.backup"]))

    def test_rename_from_lockfile_to_regular_kept_with_warning(self):
        diff = rename("package-lock.json", "docs/lock-copy.json")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned),
                         (["docs/lock-copy.json"], [], ["docs/lock-copy.json"]))

    def test_binary_section_kept_for_edit_file(self):
        diff = ("diff --git a/assets/logo.png b/assets/logo.png\n"
                "index 1111111..2222222 100644\n"
                "Binary files a/assets/logo.png and "
                "b/assets/logo.png differ\n")
        out, kept, removed, warned = pc.clean(diff, ["assets/logo.png"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned),
                         (["assets/logo.png"], [], []))

    def test_new_binary_pyc_removed(self):
        diff = ("diff --git a/src/app.pyc b/src/app.pyc\n"
                "new file mode 100644\nindex 0000000..1111111\n"
                "Binary files /dev/null and b/src/app.pyc differ\n")
        out, kept, removed, _ = pc.clean(diff, ["src/app.py"])
        self.assertEqual((out, kept, removed), ("", [], ["src/app.pyc"]))

    def test_git_binary_patch_body_carried_with_its_section(self):
        binary = ("diff --git a/assets/logo.png b/assets/logo.png\n"
                  "index 1111111..2222222 100644\n"
                  "GIT binary patch\nliteral 3\nKcmZQzU|?*2#}a\n\n"
                  "literal 0\nHcmV?d00001\n\n")
        diff = binary + modify("package-lock.json")
        out, kept, removed, _ = pc.clean(diff, ["assets/logo.png"])
        self.assertEqual(out, binary)
        self.assertEqual((kept, removed),
                         (["assets/logo.png"], ["package-lock.json"]))

    def test_plain_unified_diff_without_git_headers(self):
        plain = ("--- package-lock.json\t2026-01-01 10:00\n"
                 "+++ package-lock.json\t2026-01-02 10:00\n"
                 "@@ -1 +1 @@\n-old\n+new\n"
                 "--- src/app.js\t2026-01-01 10:00\n"
                 "+++ src/app.js\t2026-01-02 10:00\n"
                 "@@ -1 +1 @@\n-old\n+new\n")
        out, kept, removed, warned = pc.clean(plain, ["src/app.js"])
        self.assertTrue(out.startswith("--- src/app.js"))
        self.assertEqual((kept, removed, warned),
                         (["src/app.js"], ["package-lock.json"], []))

    def test_hunk_content_looking_like_headers_does_not_split(self):
        tricky = ("diff --git a/src/app.js b/src/app.js\n"
                  "index 1111111..2222222 100644\n"
                  "--- a/src/app.js\n+++ b/src/app.js\n"
                  "@@ -1,2 +1,2 @@\n start\n"
                  "--- old marker\n+++ new marker\n")
        diff = tricky + modify("yarn.lock")
        out, kept, removed, _ = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, tricky)
        self.assertEqual((kept, removed), (["src/app.js"], ["yarn.lock"]))

    def test_similar_names_are_not_junk(self):
        for name in ("docs/package-lock.json.md", "src/yarn.lock.txt",
                     "src/backup.js", "src/node_modules_notes.txt"):
            with self.subTest(name=name):
                out, _, removed, warned = pc.clean(
                    new_file(name), ["src/app.js"])
                self.assertNotEqual(out, "")
                self.assertEqual((removed, warned), ([], [name]))

    def test_edit_list_prefix_forms_match(self):
        for entry in ("src/app.js", "a/src/app.js", "./src/app.js"):
            with self.subTest(entry=entry):
                _, kept, _, warned = pc.clean(modify("src/app.js"), [entry])
                self.assertEqual((kept, warned), (["src/app.js"], []))

    def test_quoted_path_with_spaces(self):
        diff = ('diff --git "a/my notes.txt" "b/my notes.txt"\n'
                "index 1111111..2222222 100644\n"
                '--- "a/my notes.txt"\n+++ "b/my notes.txt"\n'
                "@@ -1 +1 @@\n-old\n+new\n")
        out, kept, removed, warned = pc.clean(diff, ["my notes.txt"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned), (["my notes.txt"], [], []))

    def test_preamble_preserved(self):
        preamble = ("From abc123 Mon Sep 17 00:00:00 2001\n"
                    "Subject: [PATCH] tweak the app\n\n---\n")
        diff = preamble + modify("src/app.js") + modify("poetry.lock")
        out, kept, removed, _ = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, preamble + modify("src/app.js"))
        self.assertEqual((kept, removed), (["src/app.js"], ["poetry.lock"]))

    def test_empty_input_is_empty_output(self):
        self.assertEqual(pc.clean("", ["src/app.js"]), ("", [], [], []))
        self.assertEqual(pc.clean("\n", []), ("\n", [], [], []))

    def test_no_newline_marker_and_multi_hunk(self):
        diff = ("diff --git a/src/app.js b/src/app.js\n"
                "index 1111111..2222222 100644\n"
                "--- a/src/app.js\n+++ b/src/app.js\n"
                "@@ -1 +1 @@\n-old\n\\ No newline at end of file\n"
                "+new\n\\ No newline at end of file\n"
                "@@ -5 +5 @@\n-before\n+after\n")
        out, kept, removed, warned = pc.clean(diff, ["src/app.js"])
        self.assertEqual(out, diff)
        self.assertEqual((kept, removed, warned), (["src/app.js"], [], []))

    def test_garbage_is_a_parse_error(self):
        with self.assertRaises(pc.ParseError):
            pc.clean("this is not a diff at all\njust words\n", [])

    def test_malformed_hunk_header_is_a_parse_error(self):
        diff = modify("src/app.js").replace("@@ -1 +1 @@", "@@ nonsense @@")
        with self.assertRaises(pc.ParseError):
            pc.clean(diff, ["src/app.js"])

    def test_truncated_hunk_is_a_parse_error(self):
        diff = modify("src/app.js").replace("@@ -1 +1 @@", "@@ -1,5 +1,5 @@")
        with self.assertRaises(pc.ParseError):
            pc.clean(diff, ["src/app.js"])

    def test_bad_line_inside_hunk_is_a_parse_error(self):
        diff = ("diff --git a/src/app.js b/src/app.js\n"
                "--- a/src/app.js\n+++ b/src/app.js\n"
                "@@ -2,2 +2,2 @@\n-old\nbogus line\n")
        with self.assertRaises(pc.ParseError):
            pc.clean(diff, ["src/app.js"])

    def test_minus_line_without_plus_line_is_a_parse_error(self):
        diff = ("diff --git a/src/app.js b/src/app.js\n"
                "--- a/src/app.js\n@@ -1 +1 @@\n-old\n+new\n")
        with self.assertRaises(pc.ParseError):
            pc.clean(diff, ["src/app.js"])


class CliTests(unittest.TestCase):
    def test_stdin_stdout_is_clean_diff_summary_on_stderr(self):
        diff = (modify("src/app.js") + modify("src/util.js")
                + modify("package-lock.json") + new_file("src/app.js.bak"))
        result = run_cli(["--edit-files", "src/app.js"], diff)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout,
                         modify("src/app.js") + modify("src/util.js"))
        self.assertIn("warning: kept files not on edit list: src/util.js",
                      result.stderr)
        self.assertIn("kept 2 files, removed 2 "
                      "(package-lock.json, src/app.js.bak)", result.stderr)

    def test_file_argument_and_repeated_edit_files(self):
        diff = modify("src/app.js") + modify("src/util.js")
        with tempfile.NamedTemporaryFile(
                "w", suffix=".patch", delete=False) as handle:
            handle.write(diff)
            path = handle.name
        try:
            result = run_cli([path, "--edit-files", "src/app.js",
                              "--edit-files", "src/util.js"], "")
        finally:
            os.unlink(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, diff)
        self.assertIn("kept 2 files, removed 0 ()", result.stderr)
        self.assertNotIn("warning", result.stderr)

    def test_unparsable_input_exits_2_with_empty_stdout(self):
        result = run_cli(["--edit-files", "src/app.js"], "hello there\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("cannot parse diff", result.stderr)

    def test_empty_stdin_exits_0(self):
        result = run_cli(["--edit-files", "src/app.js"], "")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("kept 0 files, removed 0 ()", result.stderr)

    def test_missing_input_file_exits_2(self):
        result = run_cli(["/nonexistent/nope.patch",
                          "--edit-files", "src/app.js"], "")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
