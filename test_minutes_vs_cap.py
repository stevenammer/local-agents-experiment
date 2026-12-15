#!/usr/bin/env python3
"""Tests for minutes_vs_cap.py. Synthetic fixtures only."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import minutes_vs_cap as mvc


def receipt(minutes_by_task, total=60.0):
    return {
        "steps": 10, "passed": 1, "total_min": total,
        "tasks": {
            label: {"rc": 0, "patch_bytes": 1,
                    "minutes": minutes}
            for label, minutes in minutes_by_task.items()
        },
    }


class CapCase(unittest.TestCase):
    def run_tool(self, files, args=("run1",)):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, str):
                path.write_text(data, encoding="utf-8")
            else:
                path.write_text(json.dumps(data),
                                encoding="utf-8")
        argv = []
        for arg in args:
            argv.append(arg if arg.startswith("-")
                        or arg.replace(".", "").isdigit()
                        else str(root / arg))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = mvc.main(argv)
        return code, out.getvalue(), err.getvalue()


class TestFlags(CapCase):
    def test_near_over_clear(self):
        code, out, _ = self.run_tool({
            "run1/canary-receipt.json": receipt({
                "T1": 10, "T2": 20, "T3": 24.9,
                "T4": 25, "T5": 27.5,
            }),
        })
        self.assertEqual(code, 0)
        self.assertIn("T1: minutes=10 pct_of_cap=40.0 "
                      "headroom=15 flag=clear", out)
        self.assertIn("T2: minutes=20 pct_of_cap=80.0 "
                      "headroom=5 flag=near_cap", out)
        self.assertIn("flag=near_cap", out)
        self.assertIn("T4: minutes=25", out)
        self.assertIn("flag=over_cap", out)
        self.assertIn("summary: run=run1 tasks=5 "
                      "near_cap=2 over_cap=2 unknown=0",
                      out)
        self.assertIn("cap_minutes=25", out)
        self.assertIn("self_check=ok", out)

    def test_custom_cap(self):
        code, out, _ = self.run_tool(
            {"run1/canary-receipt.json":
             receipt({"T1": 9})},
            args=("--cap-minutes", "10", "run1"))
        self.assertEqual(code, 0)
        self.assertIn("flag=near_cap", out)
        self.assertIn("cap_minutes=10", out)

    def test_receipt_file_input(self):
        code, out, _ = self.run_tool(
            {"run1/canary-receipt.json":
             receipt({"T1": 5})},
            args=("run1/canary-receipt.json",))
        self.assertEqual(code, 0)
        self.assertIn("run=run1", out)

    def test_list_form_tasks(self):
        data = {"total_min": 9, "tasks": [
            {"task": "T1", "minutes": 21},
            {"task": "T2", "minutes": 3},
        ]}
        code, out, _ = self.run_tool(
            {"run1/canary-receipt.json": data})
        self.assertEqual(code, 0)
        self.assertIn("near_cap=1", out)


class TestFailClosed(CapCase):
    def test_unknown_minutes_fails_but_prints(self):
        data = receipt({"T1": 5})
        data["tasks"]["T2"] = {"rc": 1}
        code, out, _ = self.run_tool(
            {"run1/canary-receipt.json": data})
        self.assertEqual(code, 2)
        self.assertIn("T2: minutes=unknown", out)
        self.assertIn("unknown=1", out)

    def test_missing_receipt(self):
        code, _, err = self.run_tool(
            {"run1/notes.json": {"x": 1}})
        self.assertEqual(code, 2)
        self.assertIn("no canary-receipt.json", err)

    def test_invalid_json(self):
        code, _, _ = self.run_tool(
            {"run1/canary-receipt.json": "{bad"})
        self.assertEqual(code, 2)

    def test_non_positive_cap(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = mvc.main(["--cap-minutes", "0", "x"])
        self.assertEqual(code, 2)


class TestUnits(unittest.TestCase):
    def test_flag_boundaries(self):
        self.assertEqual(mvc.flag_for(19.99, 25), "clear")
        self.assertEqual(mvc.flag_for(20.0, 25), "near_cap")
        self.assertEqual(mvc.flag_for(24.99, 25),
                         "near_cap")
        self.assertEqual(mvc.flag_for(25.0, 25), "over_cap")
        self.assertEqual(mvc.flag_for(None, 25), "unknown")

    def test_bool_minutes_unknown(self):
        _, tasks = mvc.parse_receipt(
            {"tasks": {"T1": {"minutes": True}}})
        self.assertIsNone(tasks["T1"])


if __name__ == "__main__":
    unittest.main()
