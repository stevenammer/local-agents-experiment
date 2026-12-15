#!/usr/bin/env python3
"""Tests for planted_edit_check.py, on temp trees only.

Run with: python3 -m unittest test_planted_edit_check -v
"""

import os
import tempfile
import unittest

import planted_edit_check as check

BASE_FILE = "alpha\nbeta\ngamma\n"
PLANTED_PATCH = """\
--- a/code.py
+++ b/code.py
@@ -1,3 +1,3 @@
 alpha
-beta
+beta planted
 gamma
"""
RETURNED_PRESENT = """\
diff --git a/code.py b/code.py
--- a/code.py
+++ b/code.py
@@ -10,3 +10,4 @@
 context
-beta
+beta planted
+extra lane work
"""


class PlantedEditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = self.tmp.name
        self.base = os.path.join(root, "base")
        os.makedirs(self.base)
        self.write(os.path.join(self.base, "code.py"), BASE_FILE)
        self.planted = os.path.join(root, "planted.patch")
        self.write(self.planted, PLANTED_PATCH)
        self.returned = os.path.join(root, "returned.patch")

    @staticmethod
    def write(path, text):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def run_check(self, returned_text, planted=None):
        self.write(self.returned, returned_text)
        return check.check(self.base, planted or self.planted,
                           self.returned)

    def test_present_despite_different_context(self):
        result = self.run_check(RETURNED_PRESENT)
        self.assertEqual(result["verdict"], "present")
        self.assertEqual(result["found_lines"], 2)
        self.assertEqual(result["planted_lines"], 2)
        self.assertFalse(result["returned_patch_empty"])

    def test_empty_returned_patch_is_absent_not_an_error(self):
        result = self.run_check("")
        self.assertEqual(result["verdict"], "absent")
        self.assertTrue(result["returned_patch_empty"])
        self.assertEqual(result["found_lines"], 0)
        self.assertEqual(
            result["files"]["code.py"]["missing_added"],
            ["beta planted"])

    def test_partial(self):
        returned = ("--- a/code.py\n+++ b/code.py\n@@ -1 +1 @@\n"
                    "-beta\n+beta\n")
        result = self.run_check(returned)
        self.assertEqual(result["verdict"], "partial")
        self.assertEqual(result["found_lines"], 1)

    def test_same_line_in_wrong_file_does_not_count(self):
        returned = ("--- a/other.py\n+++ b/other.py\n@@ -1 +1 @@\n"
                    "-beta\n+beta planted\n")
        result = self.run_check(returned)
        self.assertEqual(result["verdict"], "absent")

    def test_duplicate_lines_count_with_multiplicity(self):
        planted = os.path.join(self.tmp.name, "dup.patch")
        self.write(planted,
                   "--- a/code.py\n+++ b/code.py\n@@ -1 +1,3 @@\n"
                   " alpha\n+same\n+same\n")
        once = ("--- a/code.py\n+++ b/code.py\n@@ -1 +1,2 @@\n"
                " alpha\n+same\n")
        result = self.run_check(once, planted=planted)
        self.assertEqual(result["verdict"], "partial")
        twice = once + "+same\n"
        result = self.run_check(twice, planted=planted)
        self.assertEqual(result["verdict"], "present")

    def test_planted_tree(self):
        planted_tree = os.path.join(self.tmp.name, "planted_tree")
        os.makedirs(planted_tree)
        self.write(os.path.join(planted_tree, "code.py"),
                   "alpha\nbeta planted\ngamma\n")
        self.write(os.path.join(planted_tree, "new.py"),
                   "brand new\n")
        returned = RETURNED_PRESENT + (
            "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n"
            "+brand new\n")
        result = self.run_check(returned, planted=planted_tree)
        self.assertEqual(result["verdict"], "present")
        self.assertEqual(result["planted_lines"], 3)

    def test_planted_deletion(self):
        planted_tree = os.path.join(self.tmp.name, "planted_tree")
        os.makedirs(planted_tree)
        self.write(os.path.join(planted_tree, "code.py"),
                   "alpha\ngamma\n")
        result = self.run_check("", planted=planted_tree)
        self.assertEqual(result["verdict"], "absent")
        self.assertEqual(
            result["files"]["code.py"]["missing_removed"], ["beta"])

    def test_empty_planted_edit_cannot_tell(self):
        empty = os.path.join(self.tmp.name, "empty.patch")
        self.write(empty, "")
        result = self.run_check(RETURNED_PRESENT, planted=empty)
        self.assertEqual(result["verdict"], "cannot_tell")
        self.assertEqual(result["planted_lines"], 0)

    def test_planted_patch_must_fit_base(self):
        bad = os.path.join(self.tmp.name, "bad.patch")
        self.write(bad,
                   "--- a/code.py\n+++ b/code.py\n@@ -1 +1 @@\n"
                   "-not in base\n+whatever\n")
        with self.assertRaises(ValueError):
            self.run_check(RETURNED_PRESENT, planted=bad)
        missing = os.path.join(self.tmp.name, "missing.patch")
        self.write(missing,
                   "--- a/nope.py\n+++ b/nope.py\n@@ -1 +1 @@\n"
                   "-x\n+y\n")
        with self.assertRaises(ValueError):
            self.run_check(RETURNED_PRESENT, planted=missing)

    def test_garbage_returned_patch_is_an_error(self):
        with self.assertRaises(ValueError):
            self.run_check("the lane said it was done\n")

    def test_parse_patch_new_and_deleted_files(self):
        parsed = check.parse_patch(
            "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+hi\n"
            "--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-bye\n")
        self.assertTrue(parsed["new.py"]["is_new"])
        self.assertEqual(parsed["new.py"]["added"], ["hi"])
        self.assertTrue(parsed["old.py"]["is_deleted"])
        self.assertEqual(parsed["old.py"]["removed"], ["bye"])

    def test_exit_codes(self):
        self.assertEqual(check.EXIT_CODES["present"], 0)
        self.assertEqual(check.EXIT_CODES["absent"], 1)
        self.assertEqual(check.EXIT_CODES["partial"], 1)
        self.assertEqual(check.EXIT_CODES["cannot_tell"], 3)


if __name__ == "__main__":
    unittest.main()
