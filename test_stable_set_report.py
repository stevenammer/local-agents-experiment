"""Tests for stable_set_report.py. Run: python3 -m unittest."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import stable_set_report as tool


def run(passes=(), fails=(), unknowns=()):
    records = [{"task": t, "vault_rc": 0} for t in passes]
    records += [{"task": t, "vault_rc": 1} for t in fails]
    records += [{"task": t, "vault_rc": None} for t in unknowns]
    return tool.parse_run(json.dumps(records))


class TestSets(unittest.TestCase):
    def test_doc37_shape(self):
        # v5 pass T1,T6; v8 pass T6: T6 always, T1 flip,
        # T2..T5 never across these two runs.
        v5 = run(passes=("T1", "T6"), fails=("T2", "T3", "T4", "T5"))
        v8 = run(passes=("T6",),
                 fails=("T1", "T2", "T3", "T4", "T5"))
        result = tool.report([v5, v8])
        self.assertEqual(result["sets"]["always_pass"], ["T6"])
        self.assertEqual(result["sets"]["flip"], ["T1"])
        self.assertEqual(result["sets"]["never_pass"],
                         ["T2", "T3", "T4", "T5"])
        self.assertEqual(result["sets"]["indeterminate"], [])

    def test_unknown_blocks_always_and_never(self):
        result = tool.report([
            run(passes=("T1",), fails=("T2",)),
            run(unknowns=("T1", "T2")),
        ])
        self.assertEqual(result["sets"]["always_pass"], [])
        self.assertEqual(result["sets"]["never_pass"], [])
        self.assertEqual(result["sets"]["indeterminate"],
                         ["T1", "T2"])

    def test_missing_blocks_and_counts_separately(self):
        result = tool.report([
            run(passes=("T1", "T2")),
            run(passes=("T1",)),
        ])
        self.assertEqual(result["sets"]["always_pass"], ["T1"])
        self.assertEqual(result["per_task"]["T2"]["missing"], 1)
        self.assertEqual(result["per_task"]["T2"]["group"],
                         "indeterminate")

    def test_flip_with_unknown_still_flip(self):
        result = tool.report([
            run(passes=("T1",)), run(fails=("T1",)),
            run(unknowns=("T1",)),
        ])
        self.assertEqual(result["sets"]["flip"], ["T1"])
        self.assertEqual(result["per_task"]["T1"]["unknown"], 1)

    def test_all_unknown_indeterminate(self):
        result = tool.report([run(unknowns=("T1",))])
        self.assertEqual(result["sets"]["indeterminate"], ["T1"])
        self.assertTrue(any("one run" in c
                            for c in result["caveats"]))

    def test_single_run_flagged(self):
        result = tool.report([run(passes=("T1",), fails=("T2",))])
        self.assertEqual(result["sets"]["always_pass"], ["T1"])
        self.assertTrue(any("one observation" in c
                            for c in result["caveats"]))

    def test_duplicates_and_conflicts(self):
        dup = tool.parse_run(json.dumps([
            {"task": "T1", "vault_rc": 0},
            {"task": "T1", "vault_rc": 0},
            {"task": "T2", "vault_rc": 0},
            {"task": "T2", "vault_rc": 1},
        ]))
        result = tool.report([dup, run(passes=("T1", "T2"))])
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(result["sets"]["always_pass"], ["T1"])
        self.assertEqual(result["per_task"]["T2"]["unknown"], 1)


class TestLabelsAndParsing(unittest.TestCase):
    def test_real_ids_relabeled_never_printed(self):
        runs = [tool.parse_run(json.dumps([
                    {"task": "alpha-real-id", "vault_rc": 0},
                    {"task": "beta-real-id", "vault_rc": 1}])),
                tool.parse_run(json.dumps([
                    {"task": "beta-real-id", "vault_rc": 0},
                    {"task": "alpha-real-id", "vault_rc": 0}]))]
        result = tool.report(runs)
        text = tool.format_report(result)
        self.assertNotIn("real-id", text)
        self.assertEqual(result["sets"]["always_pass"], ["T1"])
        self.assertEqual(result["sets"]["flip"], ["T2"])

    def test_t_labels_sorted_numerically(self):
        result = tool.report([run(passes=("T10", "T2", "T1"))])
        self.assertEqual(list(result["per_task"]),
                         ["T1", "T2", "T10"])

    def test_input_forms_and_rc_spelling(self):
        forms = [
            json.dumps([{"task": "T1", "rc": 0}]),
            json.dumps({"results": [{"task": "T1",
                                     "vault_rc": 0}]}),
            json.dumps({"T1": 0}),
            json.dumps({"task": "T1", "vault_rc": 0}),
        ]
        for text in forms:
            self.assertEqual(tool.parse_run(text),
                             [("T1", "pass")])

    def test_bad_rc_is_unknown_not_fail(self):
        for rc in (None, "0", 0.0, True):
            parsed = tool.parse_run(json.dumps(
                [{"task": "T1", "vault_rc": rc}]))
            self.assertEqual(parsed, [("T1", "unknown")])
        parsed = tool.parse_run(json.dumps([{"task": "T1"}]))
        self.assertEqual(parsed, [("T1", "unknown")])

    def test_bad_input(self):
        with self.assertRaises(tool.BadInput):
            tool.report([])
        with self.assertRaises(tool.BadInput):
            tool.report([[]])
        with self.assertRaises(tool.BadInput):
            tool.parse_run("{broken")
        with self.assertRaises(tool.BadInput):
            tool.parse_run(json.dumps([{"vault_rc": 0}]))


class TestCli(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for index, passes in enumerate((("T1", "T6"),
                                            ("T6",))):
                path = Path(tmp) / f"run{index}.json"
                path.write_text(json.dumps(
                    [{"task": t,
                      "vault_rc": 0 if t in passes else 1}
                     for t in ("T1", "T6")]), encoding="utf-8")
                paths.append(str(path))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(tool.main(paths), 0)
            self.assertIn("always_pass: T6", out.getvalue())
            self.assertIn("flip: T1", out.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(
                    tool.main(paths + ["--json"]), 0)
            self.assertEqual(json.loads(out.getvalue())
                             ["sets"]["flip"], ["T1"])
            with redirect_stderr(io.StringIO()):
                self.assertEqual(
                    tool.main(["/nonexistent/x.json"]), 2)


if __name__ == "__main__":
    unittest.main()
