#!/usr/bin/env python3
"""Tests for run_compare.py. Synthetic fixtures only."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import run_compare

TASKS = ["T1", "T2", "T3", "T4", "T5", "T6"]


def scores_csv(runs):
    lines = ["run,task,vault_rc"]
    for run, passes in runs.items():
        for task in TASKS:
            rc = 0 if task in passes else 1
            lines.append(f"{run},{task},{rc}")
    return "\n".join(lines) + "\n"


class CompareCase(unittest.TestCase):
    def run_tool(self, csv_text, extra_files=None,
                 extra_args=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "scores.csv").write_text(
            csv_text, encoding="utf-8")
        for name, data in (extra_files or {}).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, str):
                path.write_text(data, encoding="utf-8")
            else:
                path.write_text(json.dumps(data),
                                encoding="utf-8")
        argv = ["--scores", str(root / "scores.csv")]
        argv += [str(root / arg) for arg in extra_args]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run_compare.main(argv)
        return code, out.getvalue(), err.getvalue()


class TestTable(CompareCase):
    def test_counts_intervals_and_cant_tell(self):
        code, out, _ = self.run_tool(scores_csv({
            "v5": {"T5", "T6"},
            "v10": {"T1", "T5", "T6"},
        }))
        self.assertEqual(code, 0)
        self.assertIn("task: v5 v10", out)
        self.assertIn("T1: 0 1", out)
        self.assertIn("run v10: vault_pass=3/6 "
                      "clopper_pearson_95=[0.118, 0.882]",
                      out)
        self.assertIn("discordant v5_only=0 v10_only=1",
                      out)
        self.assertIn("sign_test_p=1.0000", out)
        self.assertIn("can't tell at this n", out)
        self.assertIn("self_check=ok", out)

    def test_six_discordant_one_way_clears(self):
        code, out, _ = self.run_tool(scores_csv({
            "a": set(), "b": set(TASKS),
        }))
        self.assertEqual(code, 0)
        self.assertIn("sign_test_p=0.0312", out)
        self.assertIn("screening signal, not evidence",
                      out)

    def test_five_discordant_still_cant_tell(self):
        code, out, _ = self.run_tool(scores_csv({
            "a": {"T6"},
            "b": {"T1", "T2", "T3", "T4", "T5", "T6"},
        }))
        self.assertEqual(code, 0)
        self.assertIn("sign_test_p=0.0625", out)
        self.assertIn("can't tell", out)

    def test_identical_runs_cant_tell(self):
        code, out, _ = self.run_tool(scores_csv({
            "a": {"T1"}, "b": {"T1"},
        }))
        self.assertEqual(code, 0)
        self.assertIn("discordant a_only=0 b_only=0", out)
        self.assertIn("can't tell", out)

    def test_unshared_task_excluded_loudly(self):
        text = scores_csv({"a": {"T1"}, "b": {"T1"}})
        text = text.replace("b,T6,1\n", "")
        code, out, _ = self.run_tool(text)
        self.assertEqual(code, 0)
        self.assertIn("T6: 0 -", out)
        self.assertIn("shared=5 unshared=1", out)
        self.assertIn("run b: vault_pass=1/5", out)


class TestCrossCheck(CompareCase):
    def digest(self, labels):
        lines = [f"{label}: rc=0 patch_bytes=1"
                 for label in labels]
        lines.append("summary: tasks=6")
        lines.append("self_check=ok tasks=6")
        return "\n".join(lines) + "\n"

    def test_digest_match(self):
        code, _, err = self.run_tool(
            scores_csv({"v5": {"T1"}, "v10": {"T1"}}),
            {"v5.txt": self.digest(TASKS)},
            ("v5.txt",))
        self.assertEqual(code, 0, err)

    def test_digest_missing_task_fails(self):
        code, out, err = self.run_tool(
            scores_csv({"v5": {"T1"}, "v10": {"T1"}}),
            {"v5.txt": self.digest(TASKS[:-1])},
            ("v5.txt",))
        self.assertEqual(code, 2)
        self.assertIn("T6", err)
        self.assertIn("task: v5 v10", out)

    def test_unknown_run_label_fails(self):
        code, _, err = self.run_tool(
            scores_csv({"v5": {"T1"}, "v10": {"T1"}}),
            {"v99.txt": self.digest(TASKS)},
            ("v99.txt",))
        self.assertEqual(code, 2)
        self.assertIn("v99", err)

    def test_directory_match(self):
        files = {"v5/canary-receipt.json": {"tasks": {}},
                 "v5/notes.json": {"x": 1}}
        for task in TASKS:
            files[f"v5/{task}.json"] = {"messages": []}
        code, _, err = self.run_tool(
            scores_csv({"v5": {"T1"}, "v10": {"T1"}}),
            files, ("v5",))
        self.assertEqual(code, 0, err)


class TestFailClosed(CompareCase):
    def test_bad_header(self):
        code, _, err = self.run_tool(
            "run,task,rc\na,T1,0\nb,T1,1\n")
        self.assertEqual(code, 2)
        self.assertIn("header", err)

    def test_non_integer_rc(self):
        code, _, _ = self.run_tool(
            "run,task,vault_rc\na,T1,pass\nb,T1,1\n")
        self.assertEqual(code, 2)

    def test_duplicate_pair(self):
        code, _, _ = self.run_tool(
            "run,task,vault_rc\na,T1,0\na,T1,1\nb,T1,1\n")
        self.assertEqual(code, 2)

    def test_one_run_only(self):
        code, _, _ = self.run_tool(scores_csv(
            {"a": {"T1"}}))
        self.assertEqual(code, 2)

    def test_missing_scores_file(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = run_compare.main(
                ["--scores", "/nonexistent-xyz.csv"])
        self.assertEqual(code, 2)


class TestUnits(unittest.TestCase):
    def test_clopper_pearson_edges(self):
        low, high = run_compare.clopper_pearson(0, 6)
        self.assertEqual(low, 0.0)
        self.assertAlmostEqual(high, 0.459, places=3)
        low, high = run_compare.clopper_pearson(6, 6)
        self.assertAlmostEqual(low, 0.541, places=3)
        self.assertEqual(high, 1.0)

    def test_sign_test_values(self):
        self.assertEqual(run_compare.sign_test_p(0, 0), 1.0)
        self.assertAlmostEqual(
            run_compare.sign_test_p(0, 6), 0.03125)
        self.assertAlmostEqual(
            run_compare.sign_test_p(1, 5), 0.21875)
        self.assertEqual(run_compare.sign_test_p(3, 3), 1.0)


if __name__ == "__main__":
    unittest.main()
