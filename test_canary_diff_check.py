"""Tests for canary_diff_check.py. Run: python3 -m unittest.

The scripts here are made up; the real canary scripts are
NOT OPENED, so this is UNTESTED against them.
"""

import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import canary_diff_check as tool

OLD = ["alpha", "beta", "gamma", "delta"]


class TestCompare(unittest.TestCase):
    def test_identical(self):
        ranges, outside = tool.compare(OLD, OLD, [], [])
        self.assertEqual((ranges, outside), ([], 0))

    def test_diff_inside_markers(self):
        new = ["alpha", "# BEGIN F4", "beta changed",
               "# END F4", "gamma", "delta"]
        old = ["alpha", "# BEGIN F4", "beta",
               "# END F4", "gamma", "delta"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        self.assertEqual(regions, [(2, 4)])
        ranges, outside = tool.compare(old, new, regions, [])
        self.assertEqual(outside, 0)
        self.assertEqual(ranges,
                         ["old 3 -> new 3 (replace)"])

    def test_whole_block_inserted_inside_markers(self):
        new = ["alpha", "# BEGIN F4", "new code",
               "# END F4", "beta", "gamma", "delta"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        ranges, outside = tool.compare(OLD, new, regions, [])
        self.assertEqual(outside, 0)
        self.assertEqual(
            ranges, ["old (none after 1) -> new 2-4 (insert)"])

    def test_diff_outside_markers(self):
        new = ["alpha", "beta changed", "gamma", "delta"]
        ranges, outside = tool.compare(OLD, new, [], [])
        self.assertEqual(ranges,
                         ["old 2 -> new 2 (replace)"])
        self.assertEqual(outside, 2)

    def test_pattern_allows(self):
        new = ["alpha", "beta # f4 tweak", "gamma", "delta"]
        patterns = [re.compile(r"f4"), re.compile(r"^beta$")]
        ranges, outside = tool.compare(OLD, new, [], patterns)
        self.assertEqual(outside, 0)

    def test_pattern_partial(self):
        new = ["alpha changed", "beta # f4 tweak",
               "gamma", "delta"]
        patterns = [re.compile(r"f4"), re.compile(r"^beta$")]
        ranges, outside = tool.compare(OLD, new, [], patterns)
        self.assertEqual(outside, 2)

    def test_insertion_and_deletion_ranges(self):
        new = ["alpha", "inserted", "beta", "delta"]
        ranges, outside = tool.compare(OLD, new, [], [])
        self.assertIn("old (none after 1) -> new 2 (insert)",
                      ranges)
        self.assertIn("old 3 -> new (none after 3) (delete)",
                      ranges)
        self.assertEqual(outside, 2)

    def test_deletion_inside_region(self):
        old = ["alpha", "# BEGIN F4", "beta", "gone",
               "# END F4", "gamma"]
        new = ["alpha", "# BEGIN F4", "beta",
               "# END F4", "gamma"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        ranges, outside = tool.compare(old, new, regions, [])
        self.assertEqual(outside, 0)

    def test_deletion_just_outside_region(self):
        old = ["alpha", "gone", "# BEGIN F4", "beta",
               "# END F4"]
        new = ["alpha", "# BEGIN F4", "beta", "# END F4"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        ranges, outside = tool.compare(old, new, regions, [])
        self.assertEqual(outside, 1)

    def test_replace_spanning_region_edge(self):
        old = ["alpha", "beta"]
        new = ["# BEGIN F4", "alpha changed", "# END F4",
               "beta changed"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        ranges, outside = tool.compare(old, new, regions, [])
        # The new line after the end marker is outside, and
        # the old lines aren't covered because the replace
        # block isn't fully inside the region.
        self.assertEqual(outside, 3)

    def test_multiple_regions(self):
        new = ["# BEGIN F4", "a2", "# END F4", "mid",
               "# BEGIN F4", "b2", "# END F4"]
        old = ["# BEGIN F4", "a1", "# END F4", "mid",
               "# BEGIN F4", "b1", "# END F4"]
        regions = tool.find_regions(new, "# BEGIN F4",
                                    "# END F4")
        self.assertEqual(regions, [(1, 3), (5, 7)])
        ranges, outside = tool.compare(old, new, regions, [])
        self.assertEqual(outside, 0)


class TestRegions(unittest.TestCase):
    def test_marker_missing_is_not_an_error(self):
        self.assertEqual(
            tool.find_regions(OLD, "# BEGIN F4", "# END F4"),
            [])

    def test_unmatched_markers_raise(self):
        for lines in (["# BEGIN F4", "x"],
                      ["x", "# END F4"],
                      ["# BEGIN F4", "# BEGIN F4", "# END F4"]):
            with self.assertRaises(ValueError):
                tool.find_regions(lines, "# BEGIN F4",
                                  "# END F4")

    def test_custom_markers(self):
        lines = ["x", "# START HERE", "y", "# STOP HERE"]
        self.assertEqual(
            tool.find_regions(lines, "# START HERE",
                              "# STOP HERE"),
            [(2, 4)])


class TestCli(unittest.TestCase):
    def _run_cli(self, tmp, old_text, new_text, extra=()):
        paths = []
        for name, text in (("old.py", old_text),
                           ("new.py", new_text)):
            path = Path(tmp) / name
            path.write_text(text, encoding="utf-8")
            paths.append(str(path))
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(paths + list(extra))
        return code, out.getvalue()

    def test_identical_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "a\nb\n", "a\nb\n")
            self.assertEqual(code, 0)
            self.assertIn("no differences", text)
            self.assertTrue(text.rstrip().endswith(
                "ALLOWED: all differences inside "
                "allowed regions"))

    def test_inside_markers_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, "a\nb\n",
                "a\n# BEGIN F4\nnew\n# END F4\nb\n")
            self.assertEqual(code, 0, text)

    def test_outside_not_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "a\nb\n", "a\nc\n")
            self.assertEqual(code, 1)
            self.assertIn("old 2 -> new 2 (replace)", text)
            self.assertIn("NOT ALLOWED: 2 differing lines "
                          "outside", text)

    def test_pattern_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, "a\nb\n", "a\nb tweak\n",
                ["--allow-pattern", "tweak",
                 "--allow-pattern", "^b$"])
            self.assertEqual(code, 0, text)

    def test_marker_missing_diff_not_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "a\n", "a\nb\n")
            self.assertEqual(code, 1)
            self.assertIn("NOT ALLOWED: 1 differing lines "
                          "outside", text)

    def test_unmatched_marker_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, "a\n", "a\n# BEGIN F4\nb\n")
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("ERROR: "))

    def test_bad_regex_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, "a\n", "a\n",
                ["--allow-pattern", "[unclosed"])
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("ERROR: "))

    def test_unreadable_bad_input(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["/nonexistent/old.py",
                              "/nonexistent/new.py"])
        self.assertEqual(code, 2)
        self.assertTrue(out.getvalue().startswith("ERROR: "))


if __name__ == "__main__":
    unittest.main()
