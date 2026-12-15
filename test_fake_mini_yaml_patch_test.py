"""Tests for fake_mini_yaml_patch_test.py.

Run: python3 -m unittest

Checks the anchor count rule (0 anchors, 2 anchors),
indentation handling, refusal to insert twice, and that
only one top-level key differs between the fake config
before and after insertion. The top-level comparison is
implemented here, small and explicit, rather than imported
from an earlier queue's config_diff.py, so this file runs
standalone in any directory. Real mini.yaml NOT OPENED;
the fake config's shape follows the opened F4 config.
"""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import fake_mini_yaml_patch_test as tool

TOP_LEVEL_RE = re.compile(r"^([A-Za-z_][\w-]*):")


def top_level_sections(text):
    """{key: section text} split on column-0 keys."""
    sections = {}
    current = None
    for line in text.split("\n"):
        match = TOP_LEVEL_RE.match(line)
        if match:
            current = match.group(1)
            sections[current] = []
        if current is not None:
            sections[current].append(line)
    return {key: "\n".join(lines)
            for key, lines in sections.items()}


def differing_top_level_keys(before, after):
    a = top_level_sections(before)
    b = top_level_sections(after)
    return sorted(key for key in set(a) | set(b)
                  if a.get(key) != b.get(key))


class AnchorRuleTests(unittest.TestCase):
    def test_zero_anchors_refused(self):
        text = tool.fake_mini_yaml().replace(tool.ANCHOR,
                                             "## Other Rules")
        with self.assertRaises(tool.InsertionRefused):
            tool.insert_f4_block(text)

    def test_two_anchors_refused(self):
        text = tool.fake_mini_yaml() + f"    {tool.ANCHOR}\n"
        with self.assertRaises(tool.InsertionRefused):
            tool.insert_f4_block(text)

    def test_anchor_inside_longer_line_does_not_count(self):
        text = tool.fake_mini_yaml().replace(
            f"    {tool.ANCHOR}",
            f"    See {tool.ANCHOR} below for details")
        with self.assertRaises(tool.InsertionRefused):
            tool.insert_f4_block(text)

    def test_exactly_one_anchor_inserts(self):
        result = tool.insert_f4_block(tool.fake_mini_yaml())
        self.assertEqual(result.count(tool.F4_HEADING), 1)
        self.assertEqual(result.count(tool.ANCHOR), 1)
        self.assertLess(result.index(tool.F4_HEADING),
                        result.index(tool.ANCHOR))


class IndentationTests(unittest.TestCase):
    def test_block_takes_anchor_indentation(self):
        for indent in ("", "  ", "    ", "        "):
            result = tool.insert_f4_block(
                tool.fake_mini_yaml(indent=indent))
            self.assertIn(f"{indent}{tool.F4_HEADING}\n",
                          result, msg=repr(indent))
            self.assertIn(f"{indent}You must change", result)

    def test_blank_lines_get_no_trailing_indent(self):
        result = tool.insert_f4_block(tool.fake_mini_yaml())
        for line in result.split("\n"):
            self.assertEqual(line, line.rstrip(),
                             msg=f"trailing space in {line!r}")

    def test_tab_indent_refused(self):
        text = tool.fake_mini_yaml(indent="\t")
        with self.assertRaises(tool.InsertionRefused):
            tool.insert_f4_block(text)

    def test_anchor_line_itself_unchanged(self):
        before = tool.fake_mini_yaml()
        after = tool.insert_f4_block(before)
        anchor_line = f"    {tool.ANCHOR}"
        self.assertIn(anchor_line, before.split("\n"))
        self.assertIn(anchor_line, after.split("\n"))


class SafetyTests(unittest.TestCase):
    def test_second_insertion_refused(self):
        once = tool.insert_f4_block(tool.fake_mini_yaml())
        with self.assertRaises(tool.InsertionRefused):
            tool.insert_f4_block(once)

    def test_only_one_top_level_key_differs(self):
        before = tool.fake_mini_yaml()
        after = tool.insert_f4_block(before)
        self.assertEqual(
            differing_top_level_keys(before, after), ["agent"])

    def test_no_top_level_keys_added_or_removed(self):
        before = tool.fake_mini_yaml()
        after = tool.insert_f4_block(before)
        self.assertEqual(set(top_level_sections(before)),
                         set(top_level_sections(after)))

    def test_rest_of_config_byte_identical_outside_block(self):
        before = tool.fake_mini_yaml()
        after = tool.insert_f4_block(before)
        # Removing the inserted block and its blank line
        # must reproduce the input exactly.
        start = after.index(f"    {tool.F4_HEADING}")
        end = after.index(f"    {tool.ANCHOR}")
        self.assertEqual(after[:start] + after[end:], before)

    def test_final_newline_preserved(self):
        text = tool.fake_mini_yaml().rstrip("\n")
        result = tool.insert_f4_block(text)
        self.assertFalse(result.endswith("\n"))


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(argv)
        return code, out.getvalue()

    def test_fake_round_trip(self):
        out_path = self.dir / "mini_f4.yaml"
        code, _ = self.run_main(
            ["--fake", "--out", str(out_path)])
        self.assertEqual(code, 0)
        written = out_path.read_text()
        self.assertEqual(written.count(tool.F4_HEADING), 1)
        self.assertEqual(
            differing_top_level_keys(tool.fake_mini_yaml(),
                                     written), ["agent"])

    def test_refusal_writes_nothing_and_exits_1(self):
        config = self.dir / "mini.yaml"
        config.write_text("agent:\n  step_limit: 60\n")
        out_path = self.dir / "mini_f4.yaml"
        code, _ = self.run_main(
            [str(config), "--out", str(out_path)])
        self.assertEqual(code, 1)
        self.assertFalse(out_path.exists())

    def test_missing_config_exit_2(self):
        code, _ = self.run_main([str(self.dir / "nope.yaml")])
        self.assertEqual(code, 2)

    def test_fake_and_config_together_exit_2(self):
        code, _ = self.run_main(["--fake", "mini.yaml"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
