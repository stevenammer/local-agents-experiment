"""Tests for batch_compare.py. All fixtures are invented."""

import json
import tempfile
import unittest
from pathlib import Path

import batch_compare as bc


def row(task, passed, exit_status="Submitted", klass="HAS_PATCH"):
    return {"task": task, "exit_status": exit_status,
            "patch_bytes": 100, "steps": 5, "class": klass,
            "minutes": 10, "pass": passed}


def six_rows(passes, overflow_tasks=()):
    rows = []
    for index, passed in enumerate(passes, start=1):
        task = f"task{index}"
        if task in overflow_tasks:
            rows.append(row(task, passed,
                            "ContextWindowExceededError",
                            "OVERFLOW_WITH_PATCH"))
        else:
            rows.append(row(task, passed))
    return rows


class CompareTests(unittest.TestCase):
    def test_changes_and_discordant_pairs(self):
        a = six_rows([True, False, True, False, True, False])
        b = six_rows([True, True, False, False, True, True])
        result = bc.compare(a, b)
        self.assertEqual(result["discordant_b"], 1)  # task3
        self.assertEqual(result["discordant_c"], 2)  # task2, task6
        self.assertEqual(result["known_pairs"], 6)
        self.assertEqual(result["passes_a"], 3)
        self.assertEqual(result["passes_b"], 4)
        changes = {c["task"]: c["change"]
                   for c in result["changes"]}
        self.assertEqual(changes["task1"], "pass on both")
        self.assertEqual(changes["task4"], "fail on both")
        self.assertEqual(changes["task3"], "pass to fail")
        self.assertEqual(changes["task2"], "fail to pass")

    def test_overflow_counts(self):
        a = six_rows([False] * 6, overflow_tasks={"task1", "task2"})
        b = six_rows([False] * 6, overflow_tasks={"task1"})
        result = bc.compare(a, b)
        self.assertEqual(result["overflow_a"], 2)
        self.assertEqual(result["overflow_b"], 1)

    def test_overflow_falls_back_to_class(self):
        rows = [{"task": "t", "pass": False,
                 "class": "OVERFLOW_EMPTY"}]
        self.assertTrue(bc.is_overflow(rows[0]))
        rows = [{"task": "t", "pass": False,
                 "exit_status": "Submitted",
                 "class": "OVERFLOW_EMPTY"}]
        self.assertFalse(bc.is_overflow(rows[0]))

    def test_null_pass_is_unknown_and_excluded(self):
        a = six_rows([True, None, False, True, False, True])
        b = six_rows([False, True, True, True, False, None])
        result = bc.compare(a, b)
        self.assertEqual(result["unknown_tasks"],
                         ["task2", "task6"])
        self.assertEqual(result["known_pairs"], 4)
        self.assertEqual(result["discordant_b"], 1)
        self.assertEqual(result["discordant_c"], 1)
        report = bc.format_report(result)
        self.assertIn("excluded from discordant pairs", report)

    def test_tasks_only_on_one_side(self):
        result = bc.compare([row("a", True), row("b", False)],
                            [row("a", True), row("c", True)])
        changes = {c["task"]: c["change"]
                   for c in result["changes"]}
        self.assertEqual(changes["b"], "only in first input")
        self.assertEqual(changes["c"], "only in second input")
        self.assertEqual(result["known_pairs"], 1)

    def test_duplicate_task_is_an_error(self):
        with self.assertRaises(ValueError):
            bc.compare([row("a", True), row("a", False)], [])

    def test_report_has_power_table_line_and_no_claim(self):
        a = six_rows([True] * 6)
        b = six_rows([False] * 6)
        report = bc.format_report(bc.compare(a, b), "v3", "v4")
        self.assertIn(
            "smallest detectable difference (two-sided, alpha "
            "0.05): 6 tasks (100.0% of 6)", report)
        self.assertIn("no significance claim", report)
        self.assertNotIn("significant", report.replace(
            "no significance claim", ""))


class LoadRowsTests(unittest.TestCase):
    def _write(self, data):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False)
        json.dump(data, handle)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_plain_list_and_rows_wrapper(self):
        rows = [row("a", True)]
        self.assertEqual(bc.load_rows(self._write(rows)), rows)
        self.assertEqual(
            bc.load_rows(self._write({"rows": rows})), rows)

    def test_bad_shapes_raise(self):
        with self.assertRaises(ValueError):
            bc.load_rows(self._write({"nope": []}))
        with self.assertRaises(ValueError):
            bc.load_rows(self._write([{"pass": True}]))
        with self.assertRaises(ValueError):
            bc.load_rows(self._write(
                [{"task": "a", "pass": "yes"}]))

    def test_main_end_to_end(self):
        first = self._write(six_rows([True, False] * 3))
        second = self._write(six_rows([False, True] * 3))
        self.assertEqual(bc.main([first, second]), 0)
        self.assertEqual(bc.main([first, "/no/such/file"]), 2)


if __name__ == "__main__":
    unittest.main()
