"""Tests for patch_stats.py. All diffs here are invented."""

import tempfile
import unittest
from pathlib import Path

import patch_stats as ps

DIFF = """\
diff --git a/src/a.py b/src/a.py
--- a/src/a.py
+++ b/src/a.py
@@ -1,3 +1,3 @@
 keep
-old line
+new line
+another line
diff --git a/tests/test_a.py b/tests/test_a.py
--- a/tests/test_a.py
+++ b/tests/test_a.py
@@ -1 +1,2 @@
 keep
+assert True
"""

NEW_FILE_DIFF = """\
diff --git a/src/new.py b/src/new.py
new file mode 100644
--- /dev/null
+++ b/src/new.py
@@ -0,0 +1,2 @@
+one
+two
"""

DELETED_DIFF = """\
diff --git a/src/old.py b/src/old.py
deleted file mode 100644
--- a/src/old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-one
-two
"""


class PatchStatsTests(unittest.TestCase):
    def test_counts(self):
        stats = ps.patch_stats(DIFF)
        self.assertEqual(stats["files_touched"],
                         ["src/a.py", "tests/test_a.py"])
        self.assertEqual(stats["file_count"], 2)
        self.assertEqual(stats["lines_added"], 3)
        self.assertEqual(stats["lines_removed"], 1)
        self.assertTrue(stats["tests_touched"])
        self.assertIsNone(stats["inside_allowed"])

    def test_new_and_deleted_files(self):
        stats = ps.patch_stats(NEW_FILE_DIFF)
        self.assertEqual(stats["files_touched"], ["src/new.py"])
        self.assertEqual(stats["lines_added"], 2)
        self.assertEqual(stats["lines_removed"], 0)
        stats = ps.patch_stats(DELETED_DIFF)
        self.assertEqual(stats["files_touched"], ["src/old.py"])
        self.assertEqual(stats["lines_removed"], 2)

    def test_empty_patch(self):
        stats = ps.patch_stats("")
        self.assertEqual(stats["file_count"], 0)
        self.assertFalse(stats["tests_touched"])
        self.assertIn("paths=none", ps.format_line(stats))

    def test_allowed_exact_and_directory(self):
        stats = ps.patch_stats(DIFF, ["src/a.py", "tests/"])
        self.assertTrue(stats["inside_allowed"])
        self.assertEqual(stats["outside_allowed"], [])
        stats = ps.patch_stats(DIFF, ["src/a.py"])
        self.assertFalse(stats["inside_allowed"])
        self.assertEqual(stats["outside_allowed"],
                         ["tests/test_a.py"])

    def test_one_line_output(self):
        line = ps.format_line(ps.patch_stats(DIFF, ["src/", "tests/"]))
        self.assertNotIn("\n", line)
        self.assertIn("files=2", line)
        self.assertIn("added=3", line)
        self.assertIn("removed=1", line)
        self.assertIn("tests_touched=yes", line)
        self.assertIn("inside_allowed=yes", line)
        line = ps.format_line(ps.patch_stats(DIFF))
        self.assertIn("inside_allowed=not-given", line)

    def test_removed_dashes_inside_hunk_count_once(self):
        diff = ("--- a/x.md\n+++ b/x.md\n@@ -1,2 +1 @@\n"
                "----\n keep\n")
        stats = ps.patch_stats(diff)
        self.assertEqual(stats["lines_removed"], 1)
        self.assertEqual(stats["files_touched"], ["x.md"])

    def test_main_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "change.patch"
            path.write_text(DIFF, encoding="utf-8")
            self.assertEqual(
                ps.main([str(path), "--allowed", "src/",
                         "tests/"]), 0)
            self.assertEqual(ps.main([str(path) + ".nope"]), 2)


if __name__ == "__main__":
    unittest.main()
