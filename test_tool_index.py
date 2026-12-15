"""Tests for tool_index.py. Run: python3 -m unittest."""

import tempfile
import unittest
from pathlib import Path

import tool_index


def _write(root, name, text):
    (root / name).write_text(text, encoding="utf-8")


class TestCollect(unittest.TestCase):
    def test_rows_for_tool_test_and_untested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "alpha.py",
                   '"""Alpha does a thing.\n\nMore detail.\n"""\n')
            _write(root, "test_alpha.py",
                   '"""Tests for alpha."""\n'
                   "import unittest\n"
                   "class TestAlpha(unittest.TestCase):\n"
                   "    def test_one(self): pass\n"
                   "    def test_two(self): pass\n"
                   "    def helper(self): pass\n")
            _write(root, "beta.py", '"""Beta has no tests."""\n')
            rows = {row[0]: row for row in tool_index.collect(root)}
            self.assertEqual(rows["alpha.py"],
                             ("alpha.py", "Alpha does a thing.",
                              "yes", "2"))
            self.assertEqual(rows["test_alpha.py"][2:], ("itself", "2"))
            self.assertEqual(rows["beta.py"][2:], ("no", "-"))

    def test_module_level_test_functions_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "gamma.py", '"""Gamma."""\n')
            _write(root, "test_gamma.py",
                   '"""Tests."""\ndef test_a(): pass\n'
                   "async def test_b(): pass\n")
            rows = {row[0]: row for row in tool_index.collect(root)}
            self.assertEqual(rows["gamma.py"][3], "2")

    def test_no_docstring_and_unparseable_get_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "bare.py", "x = 1\n")
            _write(root, "broken.py", "def broken(:\n")
            rows = {row[0]: row for row in tool_index.collect(root)}
            self.assertEqual(rows["bare.py"][1], "(no docstring)")
            self.assertIn("couldn't be parsed", rows["broken.py"][1])

    def test_nothing_is_executed(self):
        # A test file that would explode on import still counts.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "delta.py", '"""Delta."""\n')
            _write(root, "test_delta.py",
                   '"""Tests."""\nraise RuntimeError("boom")\n'
                   "def test_x(): pass\n")
            rows = {row[0]: row for row in tool_index.collect(root)}
            self.assertEqual(rows["delta.py"][3], "1")

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(tool_index.main([tmp]), 0)
            self.assertEqual(
                tool_index.main([str(Path(tmp) / "gone")]), 2)


if __name__ == "__main__":
    unittest.main()
