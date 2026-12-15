"""Tests for patch_overlap.py. Run: python3 -m unittest.

Fixtures are invented patch shapes (T1..Tn style, no real
task text): plain edits, insertions, deletions, new files,
binary-style entries, and empty patches.
"""

import json
import tempfile
import unittest
from pathlib import Path

import patch_overlap as tool


def patch(path, hunks):
    """Invented git-style patch for one file.

    hunks: list of (old_start, old_len, new_start, new_len).
    """
    lines = [f"diff --git a/{path} b/{path}",
             f"--- a/{path}", f"+++ b/{path}"]
    for old_start, old_len, new_start, new_len in hunks:
        lines.append(f"@@ -{old_start},{old_len} "
                     f"+{new_start},{new_len} @@")
        lines.append(" context")
    return "\n".join(lines) + "\n"


class ParseTests(unittest.TestCase):
    def test_plain_patch(self):
        files = tool.parse_patch(patch("src/foo.py", [(10, 3, 10, 4)]))
        self.assertEqual(list(files), ["src/foo.py"])
        hunk = files["src/foo.py"][0]
        self.assertEqual(
            (hunk["old_start"], hunk["old_len"],
             hunk["new_start"], hunk["new_len"], hunk["index"]),
            (10, 3, 10, 4, 1))

    def test_omitted_length_means_one(self):
        text = ("diff --git a/x.py b/x.py\n--- a/x.py\n"
                "+++ b/x.py\n@@ -5 +5 @@\n-a\n+b\n")
        hunk = tool.parse_patch(text)["x.py"][0]
        self.assertEqual((hunk["old_len"], hunk["new_len"]), (1, 1))

    def test_new_file_uses_new_path(self):
        text = ("diff --git a/new.py b/new.py\n"
                "--- /dev/null\n+++ b/new.py\n"
                "@@ -0,0 +1,2 @@\n+x\n+y\n")
        files = tool.parse_patch(text)
        self.assertEqual(list(files), ["new.py"])
        self.assertEqual(files["new.py"][0]["old_len"], 0)

    def test_deleted_file_uses_old_path(self):
        text = ("diff --git a/gone.py b/gone.py\n"
                "--- a/gone.py\n+++ /dev/null\n"
                "@@ -1,2 +0,0 @@\n-x\n-y\n")
        self.assertEqual(list(tool.parse_patch(text)), ["gone.py"])

    def test_file_with_no_hunks_still_listed(self):
        text = ("diff --git a/blob.bin b/blob.bin\n"
                "Binary files a/blob.bin and b/blob.bin differ\n")
        self.assertEqual(tool.parse_patch(text), {"blob.bin": []})

    def test_empty_text_parses_to_nothing(self):
        self.assertEqual(tool.parse_patch(""), {})
        self.assertEqual(tool.parse_patch("  \n\n"), {})


class OverlapTests(unittest.TestCase):
    def test_same_lines_overlap(self):
        report = tool.compare(patch("a.py", [(10, 3, 10, 3)]),
                              patch("a.py", [(12, 2, 12, 2)]))
        self.assertEqual(len(report["overlapping_hunks"]), 1)
        self.assertEqual(report["file_level_only"], [])

    def test_adjacent_ranges_do_not_overlap(self):
        # A covers 10-12, B covers 13-14: shared file only.
        report = tool.compare(patch("a.py", [(10, 3, 10, 3)]),
                              patch("a.py", [(13, 2, 13, 2)]))
        self.assertEqual(report["overlapping_hunks"], [])
        self.assertEqual(report["file_level_only"], ["a.py"])

    def test_boundary_line_is_shared(self):
        report = tool.compare(patch("a.py", [(10, 3, 10, 3)]),
                              patch("a.py", [(12, 1, 12, 1)]))
        self.assertEqual(len(report["overlapping_hunks"]), 1)

    def test_old_side_decides_not_new_side(self):
        # Same base lines, but B's new side is shifted far
        # away by an earlier hunk. Still an overlap.
        a = patch("a.py", [(10, 2, 10, 2)])
        b = patch("a.py", [(1, 1, 1, 50), (10, 2, 60, 2)])
        report = tool.compare(a, b)
        self.assertEqual(len(report["overlapping_hunks"]), 1)
        pair = report["overlapping_hunks"][0]
        self.assertEqual(pair["b_hunk"], 2)
        self.assertFalse(pair["new_side_overlaps"])

    def test_insertion_point_inside_range(self):
        a = patch("a.py", [(10, 5, 10, 5)])
        b = patch("a.py", [(12, 0, 13, 3)])
        self.assertEqual(
            len(tool.compare(a, b)["overlapping_hunks"]), 1)

    def test_insertion_point_outside_range(self):
        a = patch("a.py", [(10, 5, 10, 5)])
        b = patch("a.py", [(20, 0, 21, 3)])
        self.assertEqual(tool.compare(a, b)["overlapping_hunks"], [])

    def test_same_insertion_point_overlaps(self):
        a = patch("a.py", [(7, 0, 8, 2)])
        b = patch("a.py", [(7, 0, 8, 1)])
        self.assertEqual(
            len(tool.compare(a, b)["overlapping_hunks"]), 1)

    def test_different_files_never_overlap(self):
        report = tool.compare(patch("a.py", [(1, 9, 1, 9)]),
                              patch("b.py", [(1, 9, 1, 9)]))
        self.assertEqual(report["shared_files"], [])
        self.assertEqual(report["only_a"], ["a.py"])
        self.assertEqual(report["only_b"], ["b.py"])

    def test_binary_file_overlap_is_file_level_only(self):
        text = ("diff --git a/blob.bin b/blob.bin\n"
                "Binary files a/blob.bin and b/blob.bin differ\n")
        report = tool.compare(text, text)
        self.assertEqual(report["shared_files"], ["blob.bin"])
        self.assertEqual(report["overlapping_hunks"], [])
        self.assertEqual(report["file_level_only"], ["blob.bin"])

    def test_empty_patch_overlaps_nothing_but_is_named(self):
        report = tool.compare("", patch("a.py", [(1, 1, 1, 1)]))
        self.assertTrue(report["a_empty"])
        self.assertFalse(report["b_empty"])
        self.assertEqual(report["shared_files"], [])
        self.assertIn("EMPTY", tool.format_report(report))

    def test_both_empty(self):
        report = tool.compare("", "  \n")
        self.assertTrue(report["a_empty"] and report["b_empty"])
        self.assertEqual(report["overlapping_hunks"], [])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text)
        return str(path)

    def test_exit_1_on_overlap(self):
        a = self.write("a.patch", patch("x.py", [(1, 3, 1, 3)]))
        b = self.write("b.patch", patch("x.py", [(2, 1, 2, 1)]))
        self.assertEqual(tool.main([a, b]), 1)

    def test_exit_0_on_no_shared_files(self):
        a = self.write("a.patch", patch("x.py", [(1, 3, 1, 3)]))
        b = self.write("b.patch", patch("y.py", [(1, 3, 1, 3)]))
        self.assertEqual(tool.main([a, b]), 0)

    def test_exit_0_with_empty_patch(self):
        a = self.write("a.patch", "")
        b = self.write("b.patch", patch("y.py", [(1, 3, 1, 3)]))
        self.assertEqual(tool.main([a, b]), 0)

    def test_exit_2_on_missing_file(self):
        b = self.write("b.patch", patch("y.py", [(1, 3, 1, 3)]))
        self.assertEqual(
            tool.main([str(self.dir / "nope.patch"), b]), 2)

    def test_exit_2_on_unparseable_nonempty(self):
        a = self.write("a.patch", "this isn't a patch\n")
        b = self.write("b.patch", patch("y.py", [(1, 3, 1, 3)]))
        self.assertEqual(tool.main([a, b]), 2)

    def test_json_output_parses(self):
        import contextlib
        import io
        a = self.write("a.patch", patch("x.py", [(1, 3, 1, 3)]))
        b = self.write("b.patch", patch("x.py", [(2, 1, 2, 1)]))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main([a, b, "--json"])
        self.assertEqual(code, 1)
        report = json.loads(out.getvalue())
        self.assertEqual(report["shared_files"], ["x.py"])


if __name__ == "__main__":
    unittest.main()
