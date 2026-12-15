"""Tests for exit_code_table.py. Run: python3 -m unittest.

The docstring snippets copy the conventions the earlier queues
actually used (OPENED): plain paragraph, singular with equals
signs, bare words, an indented table after an intro line, and
prose-only mentions.
"""

import tempfile
import unittest
from pathlib import Path

import exit_code_table as ect

PARAGRAPH = """Do a thing.

Exit codes: 0 on success, 2 on bad input.

Python 3.10, standard library only.
"""

SINGULAR_EQUALS = """Scan a file.

Exit code: 0 = no hits, 1 = at least one hit, 2 = unreadable input.
"""

BARE_WORDS = """Check a patch.

Exit codes: 0 present, 1 partial or absent, 2 bad input, 3
cannot_tell.
"""

WRAPPED = """Plan a batch.

Exit codes: 0 when a plan was printed (whether or not
everything fits, since this is a planning tool, not a gate),
2 on bad input or a missing limit.
"""

TABLE = """Classify an ending.

Exit codes, so a shell script can gate on the class. The old
codes haven't moved:

    0   HAS_PATCH
    10  CLEAN_SUBMIT_EMPTY
    13  ERROR, inputs read fine but the ending isn't recognized
    14  ERROR, an input is missing, unreadable, or malformed
        (the detail goes to stderr)

Bad command lines exit 2, which is argparse's usual code.
"""

REPEATED_LINES = """Probe a trajectory.

Exit codes: 0 = a submit was found
Exit codes: 1 = no submit found
Exit codes: 2 = bad input (unreadable file, no messages list)
"""

PROSE_ONLY = """Summarize a run.

A missing argument exits 2. Problems still print the table, and
the exit code is 1.
"""

NONE = """Just a tool. It doesn't mention codes at all."""


class TestParseDocstring(unittest.TestCase):
    def test_paragraph(self):
        status, codes = ect.parse_docstring(PARAGRAPH)
        self.assertEqual(status, "documented")
        self.assertEqual(codes, [(0, "on success"),
                                 (2, "on bad input")])

    def test_singular_equals(self):
        status, codes = ect.parse_docstring(SINGULAR_EQUALS)
        self.assertEqual(status, "documented")
        self.assertEqual([c for c, _ in codes], [0, 1, 2])
        self.assertEqual(codes[1][1], "at least one hit")

    def test_bare_words(self):
        status, codes = ect.parse_docstring(BARE_WORDS)
        self.assertEqual([c for c, _ in codes], [0, 1, 2, 3])
        self.assertEqual(codes[3][1], "cannot_tell")

    def test_wrapped_paragraph_keeps_parenthetical(self):
        status, codes = ect.parse_docstring(WRAPPED)
        self.assertEqual([c for c, _ in codes], [0, 2])
        self.assertIn("whether or not everything fits", codes[0][1])

    def test_table_with_wrapped_meaning(self):
        status, codes = ect.parse_docstring(TABLE)
        self.assertEqual(status, "documented")
        self.assertEqual([c for c, _ in codes], [0, 10, 13, 14])
        self.assertIn("detail goes to stderr", codes[3][1])

    def test_repeated_lines(self):
        status, codes = ect.parse_docstring(REPEATED_LINES)
        self.assertEqual(status, "documented")
        self.assertEqual([c for c, _ in codes], [0, 1, 2])
        self.assertEqual(codes[0][1], "a submit was found")

    def test_prose_only_isnt_guessed(self):
        status, codes = ect.parse_docstring(PROSE_ONLY)
        self.assertEqual(status, "prose only")
        self.assertEqual(codes, [])

    def test_undocumented(self):
        self.assertEqual(ect.parse_docstring(NONE),
                         ("undocumented", []))
        self.assertEqual(ect.parse_docstring(None),
                         ("undocumented", []))


class TestCollect(unittest.TestCase):
    def test_directory_scope_skips_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tool_a.py").write_text(
                '"""A.\n\nExit codes: 0 = fine, 2 = bad.\n"""\n')
            (root / "tool_b.py").write_text('"""B, no codes."""\n')
            (root / "test_tool_a.py").write_text(
                '"""Tests.\n\nExit codes: 0 = fine.\n"""\n')
            rows = ect.collect(root)
            tools = [tool for tool, _, _ in rows]
            self.assertEqual(tools, ["tool_a.py", "tool_a.py",
                                     "tool_b.py"])
            self.assertIn("undocumented", rows[2][2])

    def test_unparseable_file_gets_a_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "broken.py").write_text("def broken(:\n")
            rows = ect.collect(tmp)
            self.assertIn("couldn't be parsed", rows[0][2])

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(ect.main([tmp]), 0)
            self.assertEqual(
                ect.main([str(Path(tmp) / "gone")]), 2)


if __name__ == "__main__":
    unittest.main()
