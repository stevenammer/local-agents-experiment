"""Tests for exit_status_histogram.py. Fixtures are invented."""

import json
import tempfile
import unittest
from pathlib import Path

import exit_status_histogram as esh


class HistogramTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_counts_across_nested_dirs(self):
        self.write("v3/a.json",
                   {"info": {"exit_status": "Submitted"}})
        self.write("v3/deep/b.json",
                   {"info": {"exit_status": "Submitted"}})
        self.write("v4/c.json", {"info": {
            "exit_status": "ContextWindowExceededError"}})
        self.write("v4/d.json", {"info": {
            "exit_status": "RepeatedFormatError"}})
        result = esh.histogram([str(self.root / "v3"),
                                str(self.root / "v4")])
        self.assertEqual(result["files"], 4)
        self.assertEqual(result["counts"], {
            "Submitted": 2,
            "ContextWindowExceededError": 1,
            "RepeatedFormatError": 1,
        })
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["invalid"], [])

    def test_missing_and_invalid_are_separate(self):
        self.write("a.json", {"messages": []})          # no info
        self.write("b.json", {"info": {}})              # no key
        self.write("c.json", {"info": {"exit_status": None}})
        self.write("d.json", "not json at all")         # invalid
        self.write("e.json", ["a", "list"])             # invalid
        self.write("f.json", {"info": {"exit_status": 7}})
        self.write("g.json", {"info": "oops"})          # invalid
        self.write("h.json",
                   {"info": {"exit_status": "Submitted"}})
        result = esh.histogram([str(self.root)])
        self.assertEqual(result["counts"], {"Submitted": 1})
        self.assertEqual(len(result["missing"]), 3)
        self.assertEqual(len(result["invalid"]), 4)
        report = esh.format_report(result, show_invalid=True)
        self.assertIn("missing exit_status: 3", report)
        self.assertIn("invalid files: 4", report)

    def test_overlapping_dirs_dont_double_count(self):
        self.write("v3/a.json",
                   {"info": {"exit_status": "Submitted"}})
        result = esh.histogram([str(self.root),
                                str(self.root / "v3")])
        self.assertEqual(result["files"], 1)
        self.assertEqual(result["counts"], {"Submitted": 1})

    def test_non_json_files_are_ignored(self):
        self.write("notes.txt", "Submitted")
        self.write("a.json",
                   {"info": {"exit_status": "Submitted"}})
        result = esh.histogram([str(self.root)])
        self.assertEqual(result["files"], 1)

    def test_missing_dir_is_an_error(self):
        with self.assertRaises(ValueError):
            esh.histogram([str(self.root / "nope")])
        self.assertEqual(
            esh.main([str(self.root / "nope")]), 2)

    def test_main_and_json_mode(self):
        self.write("a.json",
                   {"info": {"exit_status": "Submitted"}})
        self.assertEqual(esh.main([str(self.root)]), 0)
        self.assertEqual(
            esh.main([str(self.root), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
