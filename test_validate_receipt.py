#!/usr/bin/env python3
"""Tests for validate_receipt.py, on fake receipts only.

Run with: python3 -m unittest test_validate_receipt -v
"""

import copy
import json
import os
import tempfile
import unittest

import validate_receipt

GOOD = {
    "steps": 2,
    "passed": 1,
    "minutes": 12.5,
    "build_mode": "prebuilt",
    "prebuilt_tag": "canary-fake-1",
    "tasks": [
        {"task_id": "t1", "patch_bytes": 900, "minutes": 7.0,
         "passed": True},
        {"task_id": "t2", "patch_bytes": 0, "minutes": 5.5,
         "passed": False},
    ],
    "some_future_key": {"anything": True},
}


def levels(findings):
    return [level for level, _, _ in findings]


class ValidateTest(unittest.TestCase):
    def test_good_receipt_with_unknown_keys_is_clean(self):
        self.assertEqual(validate_receipt.validate_receipt(GOOD), [])

    def test_missing_fields_are_errors(self):
        findings = validate_receipt.validate_receipt({})
        fields = {field for _, field, _ in findings}
        self.assertTrue(
            {"steps", "passed", "minutes", "build_mode", "tasks"} <= fields)
        self.assertEqual(set(levels(findings)), {"error"})

    def test_prebuilt_without_tag_is_an_error(self):
        receipt = copy.deepcopy(GOOD)
        del receipt["prebuilt_tag"]
        findings = validate_receipt.validate_receipt(receipt)
        self.assertIn(("error", "prebuilt_tag"),
                      [(level, field) for level, field, _ in findings])

    def test_source_build_needs_no_tag(self):
        receipt = copy.deepcopy(GOOD)
        receipt["build_mode"] = "source"
        receipt["prebuilt_tag"] = None
        self.assertEqual(validate_receipt.validate_receipt(receipt), [])

    def test_odd_values(self):
        receipt = copy.deepcopy(GOOD)
        receipt["passed"] = 9            # more passes than tasks
        receipt["minutes"] = 0           # warning, not an error
        receipt["tasks"][0]["patch_bytes"] = -5
        findings = validate_receipt.validate_receipt(receipt)
        by_field = {(level, field) for level, field, _ in findings}
        self.assertIn(("error", "passed"), by_field)
        self.assertIn(("warning", "minutes"), by_field)
        self.assertIn(("error", "tasks[0]"), by_field)

    def test_passed_task_with_empty_patch_warns(self):
        receipt = copy.deepcopy(GOOD)
        receipt["tasks"][0]["patch_bytes"] = 0
        findings = validate_receipt.validate_receipt(receipt)
        self.assertEqual(levels(findings), ["warning"])

    def test_permissive_shapes(self):
        # Steps as a list, minutes under an alias, patch_bytes as a
        # mapping: all accepted without complaint.
        receipt = {
            "steps": ["a", "b"],
            "passed": 1,
            "total_minutes": 3,
            "build_mode": "source",
            "patch_bytes": {"t1": 10, "t2": 0},
        }
        self.assertEqual(validate_receipt.validate_receipt(receipt), [])

    def test_non_object_and_wrong_types(self):
        self.assertEqual(
            levels(validate_receipt.validate_receipt([1, 2])), ["error"])
        receipt = copy.deepcopy(GOOD)
        receipt["steps"] = "many"
        receipt["passed"] = True  # a bool isn't a count
        self.assertEqual(
            levels(validate_receipt.validate_receipt(receipt)),
            ["error", "error"])


class MainTest(unittest.TestCase):
    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good.json")
            bad = os.path.join(tmp, "bad.json")
            with open(good, "w", encoding="utf-8") as handle:
                json.dump(GOOD, handle)
            with open(bad, "w", encoding="utf-8") as handle:
                json.dump({"steps": 1}, handle)
            self.assertEqual(validate_receipt.main([good]), 0)
            self.assertEqual(validate_receipt.main(["--json", good]), 0)
            self.assertEqual(validate_receipt.main([good, bad]), 1)
            self.assertEqual(
                validate_receipt.main([os.path.join(tmp, "nope.json")]), 1)


if __name__ == "__main__":
    unittest.main()
