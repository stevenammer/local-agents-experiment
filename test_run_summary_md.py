"""Tests for run_summary_md.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import run_summary_md as rsm

ROWS = [
    {"task": "secret-alpha-001", "exit_status": "Submitted",
     "patch_bytes": 1234, "steps": 12, "class": "HAS_PATCH",
     "minutes": 4.25, "pass": True},
    {"task": "secret-beta-002", "exit_status": None,
     "patch_bytes": 0, "steps": None, "class": "MISSING",
     "minutes": None, "pass": None},
    {"task": "secret-gamma-003", "exit_status": "Submitted",
     "patch_bytes": 0, "steps": 9, "class": "CLEAN_SUBMIT_EMPTY",
     "minutes": 7.0, "pass": False},
]


class TestBuild(unittest.TestCase):
    def test_no_original_ids_in_markdown(self):
        markdown, mapping, _ = rsm.build(ROWS)
        for row in ROWS:
            self.assertNotIn(row["task"], markdown)
        self.assertIn("| T1 |", markdown)
        self.assertIn("| T3 |", markdown)
        self.assertEqual(mapping["T1"], "secret-alpha-001")

    def test_id_hidden_in_another_cell_is_scrubbed(self):
        rows = [dict(ROWS[0], exit_status="died on secret-alpha-001")]
        markdown, _, _ = rsm.build(rows)
        self.assertNotIn("secret-alpha-001", markdown)
        self.assertIn("died on T1", markdown)

    def test_verdict_wording_and_nulls(self):
        markdown, _, _ = rsm.build(ROWS)
        self.assertIn("vault pass", markdown)
        self.assertIn("vault fail", markdown)
        self.assertIn("| T2 | - | 0 | - | MISSING | - | - |",
                      markdown)

    def test_pipe_and_newline_escaped(self):
        rows = [dict(ROWS[0], exit_status="a|b\nc")]
        markdown, _, _ = rsm.build(rows)
        self.assertIn("a\\|b c", markdown)

    def test_repeated_id_reuses_label_with_warning(self):
        markdown, mapping, warnings = rsm.build(ROWS + [ROWS[0]])
        self.assertEqual(len(mapping), 3)
        self.assertTrue(warnings)
        self.assertNotIn("secret-alpha-001", markdown)

    def test_bad_shapes_raise(self):
        with self.assertRaises(ValueError):
            rsm.build({"task": "x"})
        with self.assertRaises(ValueError):
            rsm.build([{"exit_status": "Submitted"}])
        with self.assertRaises(ValueError):
            rsm.build(["not a row"])

    def test_empty_list_is_an_empty_table(self):
        markdown, mapping, _ = rsm.build([])
        self.assertEqual(mapping, {})
        self.assertIn("0 task(s)", markdown)


class TestCli(unittest.TestCase):
    def test_mapping_defaults_beside_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "summary.json"
            out = Path(tmp) / "summary.md"
            src.write_text(json.dumps(ROWS), encoding="utf-8")
            self.assertEqual(rsm.main([str(src), "-o", str(out)]), 0)
            mapping_file = Path(tmp) / "summary.task_mapping.local.json"
            self.assertTrue(mapping_file.is_file())
            mapping = json.loads(mapping_file.read_text())
            self.assertEqual(mapping["T2"], "secret-beta-002")
            markdown = out.read_text(encoding="utf-8")
            for row in ROWS:
                self.assertNotIn(row["task"], markdown)

    def test_explicit_mapping_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.json"
            mapping_file = Path(tmp) / "map.json"
            src.write_text(json.dumps(ROWS), encoding="utf-8")
            code = rsm.main([str(src), "--mapping",
                             str(mapping_file)])
            self.assertEqual(code, 0)
            self.assertTrue(mapping_file.is_file())

    def test_bad_input_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.json"
            src.write_text("not json", encoding="utf-8")
            self.assertEqual(rsm.main([str(src)]), 2)
            self.assertEqual(rsm.main([str(Path(tmp) / "gone.json")]), 2)


if __name__ == "__main__":
    unittest.main()
