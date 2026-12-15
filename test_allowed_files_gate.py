"""Tests for allowed_files_gate.py. Diffs here are invented."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import allowed_files_gate as gate

INSIDE_DIFF = """\
diff --git a/src/a.py b/src/a.py
--- a/src/a.py
+++ b/src/a.py
@@ -1 +1 @@
-old
+new
"""

OUTSIDE_DIFF = INSIDE_DIFF + """\
diff --git a/src/secret.py b/src/secret.py
--- a/src/secret.py
+++ b/src/secret.py
@@ -1 +1 @@
-old
+new
"""

RENAME_DIFF = """\
diff --git a/src/old.py b/src/new.py
similarity index 90%
rename from src/old.py
rename to src/new.py
--- a/src/old.py
+++ b/src/new.py
@@ -1 +1 @@
-old
+new
"""


class CheckPatchTests(unittest.TestCase):
    def test_inside_passes(self):
        touched, outside = gate.check_patch(
            INSIDE_DIFF, ["src/a.py"])
        self.assertEqual(touched, ["src/a.py"])
        self.assertEqual(outside, [])

    def test_outside_is_named(self):
        touched, outside = gate.check_patch(
            OUTSIDE_DIFF, ["src/a.py"])
        self.assertEqual(outside, ["src/secret.py"])

    def test_directory_prefix_and_dot_slash(self):
        _, outside = gate.check_patch(OUTSIDE_DIFF, ["./src/"])
        self.assertEqual(outside, [])
        _, outside = gate.check_patch(INSIDE_DIFF, ["./src/a.py"])
        self.assertEqual(outside, [])

    def test_directory_prefix_doesnt_match_sibling(self):
        # src2/ isn't inside src/, and the trailing slash in
        # the allowed entry is what makes that true.
        diff = INSIDE_DIFF.replace("src/a.py", "src2/a.py")
        _, outside = gate.check_patch(diff, ["src/"])
        self.assertEqual(outside, ["src2/a.py"])

    def test_rename_touches_both_paths(self):
        touched, outside = gate.check_patch(
            RENAME_DIFF, ["src/new.py"])
        self.assertEqual(touched, ["src/old.py", "src/new.py"])
        self.assertEqual(outside, ["src/old.py"])

    def test_empty_patch_passes(self):
        touched, outside = gate.check_patch("", ["src/a.py"])
        self.assertEqual((touched, outside), ([], []))

    def test_empty_allowed_list_is_an_error(self):
        with self.assertRaises(ValueError):
            gate.check_patch(INSIDE_DIFF, [])


class MainTests(unittest.TestCase):
    def run_gate(self, diff, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "change.patch"
            path.write_text(diff, encoding="utf-8")
            return gate.main([str(path), *extra])

    def test_exit_codes(self):
        self.assertEqual(
            self.run_gate(INSIDE_DIFF, "--allowed", "src/a.py"),
            0)
        self.assertEqual(
            self.run_gate(OUTSIDE_DIFF, "--allowed", "src/a.py"),
            1)
        self.assertEqual(
            gate.main(["/no/such.patch", "--allowed", "src/"]),
            2)

    def test_exit_code_through_a_real_process(self):
        # The gate's contract is its process exit code, so check
        # that too, not just main()'s return value.
        here = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "change.patch"
            path.write_text(OUTSIDE_DIFF, encoding="utf-8")
            done = subprocess.run(
                [sys.executable, str(here / "allowed_files_gate.py"),
                 str(path), "--allowed", "src/a.py"],
                capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("src/secret.py", done.stdout)


if __name__ == "__main__":
    unittest.main()
