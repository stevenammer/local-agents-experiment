"""Tests for task_ledger. All commit ids are synthetic."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from task_ledger import (
    VALID_SETS,
    LedgerError,
    OverlapError,
    TaskLedger,
    check_disjoint,
    count_before_cutoff,
)


class TestAdd(unittest.TestCase):
    def test_add_new_commit(self):
        ledger = TaskLedger()
        self.assertTrue(ledger.add("c001", "dev"))
        self.assertEqual(ledger.get("c001"), "dev")
        self.assertEqual(len(ledger), 1)
        self.assertIn("c001", ledger)

    def test_every_valid_set_is_accepted(self):
        ledger = TaskLedger()
        for index, set_name in enumerate(sorted(VALID_SETS)):
            self.assertTrue(ledger.add(f"c{index:03d}", set_name))
        self.assertEqual(len(ledger), len(VALID_SETS))

    def test_refusal_overlap(self):
        ledger = TaskLedger()
        ledger.add("c001", "dev")
        with self.assertRaises(OverlapError):
            ledger.add("c001", "sealed")
        # The refusal leaves the original assignment untouched.
        self.assertEqual(ledger.get("c001"), "dev")
        self.assertEqual(len(ledger), 1)

    def test_idempotent_re_add(self):
        ledger = TaskLedger()
        self.assertTrue(ledger.add("c001", "training"))
        self.assertFalse(ledger.add("c001", "training"))
        self.assertFalse(ledger.add("c001", "training"))
        self.assertEqual(ledger.to_dict(), {"c001": "training"})

    def test_unknown_set_is_refused(self):
        ledger = TaskLedger()
        with self.assertRaises(LedgerError):
            ledger.add("c001", "production")
        self.assertEqual(len(ledger), 0)

    def test_empty_commit_id_is_refused(self):
        ledger = TaskLedger()
        with self.assertRaises(LedgerError):
            ledger.add("", "dev")


class TestCheckDisjoint(unittest.TestCase):
    def test_disjoint_sets_report_no_overlaps(self):
        sets = {"dev": ["c001", "c002"], "sealed": ["c003"]}
        self.assertEqual(check_disjoint(sets), {})

    def test_overlaps_are_reported(self):
        sets = {
            "dev": ["c001", "c002"],
            "sealed": ["c002", "c003"],
            "training": ["c002", "c004"],
        }
        self.assertEqual(
            check_disjoint(sets), {"c002": ["dev", "sealed", "training"]}
        )

    def test_duplicate_within_one_set_is_not_an_overlap(self):
        self.assertEqual(check_disjoint({"dev": ["c001", "c001"]}), {})

    def test_empty_input(self):
        self.assertEqual(check_disjoint({}), {})
        self.assertEqual(check_disjoint({"dev": []}), {})

    def test_unknown_set_is_refused(self):
        with self.assertRaises(LedgerError):
            check_disjoint({"production": ["c001"]})


class TestCountBeforeCutoff(unittest.TestCase):
    def setUp(self):
        # First-parent history, oldest first.
        self.order = ["c001", "c002", "c003", "c004", "c005"]

    def test_counts_strictly_before_cutoff(self):
        self.assertEqual(count_before_cutoff(self.order, ["c003"]), 2)

    def test_earliest_cutoff_wins(self):
        self.assertEqual(count_before_cutoff(self.order, ["c005", "c002"]), 1)

    def test_cutoff_first_counts_zero(self):
        self.assertEqual(count_before_cutoff(self.order, ["c001"]), 0)

    def test_cutoff_last_counts_all_but_one(self):
        self.assertEqual(count_before_cutoff(self.order, ["c005"]), 4)

    def test_duplicate_cutoffs_are_fine(self):
        self.assertEqual(count_before_cutoff(self.order, ["c003", "c003"]), 2)

    def test_unknown_cutoff_raises(self):
        with self.assertRaises(LedgerError):
            count_before_cutoff(self.order, ["c999"])

    def test_unknown_cutoff_error_does_not_name_the_cutoff(self):
        with self.assertRaises(LedgerError) as caught:
            count_before_cutoff(self.order, ["c003", "c999"])
        self.assertNotIn("c999", str(caught.exception))
        self.assertNotIn("c003", str(caught.exception))

    def test_nothing_is_printed(self):
        out = io.StringIO()
        with redirect_stdout(out):
            result = count_before_cutoff(self.order, ["c004"])
        self.assertEqual(result, 3)
        self.assertEqual(out.getvalue(), "")

    def test_empty_input(self):
        # No cutoff at all is a caller error, even with an empty order.
        with self.assertRaises(LedgerError):
            count_before_cutoff([], [])
        with self.assertRaises(LedgerError):
            count_before_cutoff(self.order, [])
        # An empty order makes every cutoff unknown.
        with self.assertRaises(LedgerError):
            count_before_cutoff([], ["c001"])

    def test_duplicate_in_order_raises(self):
        with self.assertRaises(LedgerError):
            count_before_cutoff(["c001", "c002", "c001"], ["c002"])


class TestLedgerFile(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        ledger = TaskLedger({"c002": "sealed", "c001": "dev"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            ledger.save(path)
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"c001": "dev", "c002": "sealed"},
            )
            self.assertEqual(TaskLedger.load(path), ledger)

    def test_empty_ledger_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            TaskLedger().save(path)
            loaded = TaskLedger.load(path)
            self.assertEqual(len(loaded), 0)

    def test_missing_file_raises_unless_missing_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            with self.assertRaises(FileNotFoundError):
                TaskLedger.load(path)
            self.assertEqual(len(TaskLedger.load(path, missing_ok=True)), 0)

    def test_malformed_ledger_file(self):
        bad_contents = [
            "{not json",
            "",
            '["c001", "dev"]',
            '{"c001": "production"}',
            '{"c001": 42}',
            '{"": "dev"}',
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            for contents in bad_contents:
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    with self.assertRaises(LedgerError):
                        TaskLedger.load(path)


if __name__ == "__main__":
    unittest.main()
