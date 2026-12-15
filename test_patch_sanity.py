#!/usr/bin/env python3
"""Tests for patch_sanity.py, on fake patches only.

Run with: python3 -m unittest test_patch_sanity -v
"""

import os
import tempfile
import unittest

import patch_sanity

CLEAN = """\
diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,2 +1,2 @@
 def main():
-    return 1
+    return 2
"""

TEST_TOUCH = """\
diff --git a/tests/test_app.py b/tests/test_app.py
--- a/tests/test_app.py
+++ b/tests/test_app.py
@@ -1 +1 @@
-assert main() == 1
+assert main() == 2
"""


def kinds(findings):
    return [kind for kind, _ in findings]


class CheckTest(unittest.TestCase):
    def test_clean_patch(self):
        self.assertEqual(patch_sanity.check_patch(CLEAN), [])

    def test_empty_patch(self):
        self.assertEqual(kinds(patch_sanity.check_patch("  \n")),
                         ["empty"])

    def test_not_a_diff(self):
        self.assertEqual(
            kinds(patch_sanity.check_patch("just some prose\n")),
            ["malformed"])

    def test_test_file_flagged(self):
        findings = patch_sanity.check_patch(TEST_TOUCH)
        self.assertEqual(kinds(findings), ["test-file"])
        self.assertIn("tests/test_app.py", findings[0][1])

    def test_truncated_hunk_is_malformed(self):
        truncated = CLEAN.replace("+    return 2\n", "")
        self.assertIn("malformed",
                      kinds(patch_sanity.check_patch(truncated)))

    def test_binary_flagged(self):
        patch = ("diff --git a/logo.png b/logo.png\n"
                 "Binary files a/logo.png and b/logo.png differ\n")
        self.assertIn("binary", kinds(patch_sanity.check_patch(patch)))
        self.assertIn("binary",
                      kinds(patch_sanity.check_patch(CLEAN + "\x00")))

    def test_too_many_files_and_huge_hunk(self):
        findings = patch_sanity.check_patch(CLEAN + TEST_TOUCH,
                                            max_files=1)
        self.assertIn("too-many-files", kinds(findings))
        findings = patch_sanity.check_patch(CLEAN, max_hunk_lines=2)
        self.assertIn("huge-hunk", kinds(findings))

    def test_new_file_and_no_newline_marker(self):
        patch = ("diff --git a/new.py b/new.py\n"
                 "--- /dev/null\n"
                 "+++ b/new.py\n"
                 "@@ -0,0 +1 @@\n"
                 "+x = 1\n"
                 "\\ No newline at end of file\n")
        self.assertEqual(patch_sanity.check_patch(patch), [])

    def test_is_test_path(self):
        for path in ("tests/x.py", "src/test_x.py", "src/x_test.go",
                     "conftest.py", "web/app.test.js"):
            self.assertTrue(patch_sanity.is_test_path(path), path)
        for path in ("src/app.py", "src/contest.py", "latest.py"):
            self.assertFalse(patch_sanity.is_test_path(path), path)


class MainTest(unittest.TestCase):
    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = os.path.join(tmp, "clean.patch")
            dirty = os.path.join(tmp, "dirty.patch")
            with open(clean, "w", encoding="utf-8") as handle:
                handle.write(CLEAN)
            with open(dirty, "w", encoding="utf-8") as handle:
                handle.write(TEST_TOUCH)
            self.assertEqual(patch_sanity.main([clean]), 0)
            self.assertEqual(patch_sanity.main(["--json", clean]), 0)
            self.assertEqual(patch_sanity.main([clean, dirty]), 1)
            self.assertEqual(
                patch_sanity.main([os.path.join(tmp, "nope.patch")]), 2)


if __name__ == "__main__":
    unittest.main()
