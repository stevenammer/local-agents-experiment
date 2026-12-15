#!/usr/bin/env python3
"""Offline tests for ledger.py. All data is invented toy data."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import ledger

SHA = "a" * 64


def record(**overrides):
    base = {
        "batch": "b1",
        "arm": "F0",
        "config_sha256": SHA,
        "task_id": "toy-1",
        "vault_result": "pass",
        "exit_class": "CLEAN_SUBMIT",
        "minutes": 12.5,
        "recorded_at": "2026-12-14T22:40:00Z",
    }
    base.update(overrides)
    return base


class ValidateTests(unittest.TestCase):
    def test_valid_record_normalizes(self):
        result = ledger.validate_record(record(
            config_sha256="A" * 64, vault_result="PASS",
            recorded_at="2026-12-14T17:40:00-05:00"))
        self.assertEqual(result["config_sha256"], SHA)
        self.assertEqual(result["vault_result"], "pass")
        self.assertEqual(result["recorded_at"],
                         "2026-12-14T22:40:00Z")

    def test_recorded_at_optional(self):
        data = record()
        del data["recorded_at"]
        self.assertNotIn("recorded_at",
                         ledger.validate_record(data))

    def test_bad_sha_shapes_rejected(self):
        for bad in ("a" * 63, "a" * 65, "g" * 64, "", 123, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                ledger.validate_record(record(config_sha256=bad))

    def test_vault_enum_enforced(self):
        for bad in ("passed", "unknown", "", None, True):
            with self.assertRaises(ValueError, msg=repr(bad)):
                ledger.validate_record(record(vault_result=bad))

    def test_minutes_rules(self):
        self.assertEqual(
            ledger.validate_record(record(minutes=0))["minutes"], 0)
        for bad in (-1, -0.5, "12", True, float("inf"),
                    float("nan"), None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                ledger.validate_record(record(minutes=bad))

    def test_missing_and_unknown_fields_rejected(self):
        data = record()
        del data["arm"]
        with self.assertRaises(ValueError):
            ledger.validate_record(data)
        with self.assertRaises(ValueError):
            ledger.validate_record(record(notes="hi"))

    def test_blank_strings_and_spaced_exit_class_rejected(self):
        for field in ("batch", "arm", "task_id", "exit_class"):
            with self.assertRaises(ValueError, msg=field):
                ledger.validate_record(record(**{field: "  "}))
        with self.assertRaises(ValueError):
            ledger.validate_record(
                record(exit_class="clean submit"))

    def test_naive_recorded_at_rejected(self):
        with self.assertRaises(ValueError):
            ledger.validate_record(
                record(recorded_at="2026-12-14T22:40:00"))
        with self.assertRaises(ValueError):
            ledger.validate_record(record(recorded_at="yesterday"))


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "runs.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_append_creates_and_reads_back(self):
        self.assertEqual(ledger.append_record(self.path, record()),
                         [])
        ledger.append_record(
            self.path, record(task_id="toy-2",
                              vault_result="fail", minutes=3))
        records, malformed = ledger.read_ledger(self.path)
        self.assertEqual(malformed, [])
        self.assertEqual([r["task_id"] for r in records],
                         ["toy-1", "toy-2"])

    def test_append_never_rewrites_existing_bytes(self):
        original = json.dumps(record()) + "\n"
        self.path.write_text(original, encoding="utf-8")
        ledger.append_record(self.path, record(task_id="toy-2"))
        self.assertTrue(
            self.path.read_text(encoding="utf-8")
            .startswith(original))

    def test_append_after_missing_final_newline(self):
        self.path.write_text(json.dumps(record()),
                             encoding="utf-8")
        ledger.append_record(self.path, record(task_id="toy-2"))
        records, malformed = ledger.read_ledger(self.path)
        self.assertEqual(malformed, [])
        self.assertEqual(len(records), 2)

    def test_malformed_lines_reported_not_fatal(self):
        lines = [
            json.dumps(record()),
            "this isn't json",
            "",
            json.dumps(record(vault_result="maybe")),
            json.dumps(record(task_id="toy-2")),
        ]
        self.path.write_text("\n".join(lines) + "\n",
                             encoding="utf-8")
        records, malformed = ledger.read_ledger(self.path)
        self.assertEqual(len(records), 2)
        self.assertEqual([m["line"] for m in malformed], [2, 3, 4])

    def test_append_warns_about_preexisting_malformed(self):
        self.path.write_text("broken\n", encoding="utf-8")
        malformed = ledger.append_record(self.path, record())
        self.assertEqual([m["line"] for m in malformed], [1])
        records, still_bad = ledger.read_ledger(self.path)
        self.assertEqual(len(records), 1)
        self.assertEqual(len(still_bad), 1)

    def test_missing_file_read_raises(self):
        with self.assertRaises(OSError):
            ledger.read_ledger(self.path)

    def test_append_creates_parent_dirs(self):
        nested = Path(self.tmp.name) / "deep" / "runs.jsonl"
        ledger.append_record(nested, record())
        self.assertTrue(nested.exists())

    def test_invalid_record_is_not_appended(self):
        with self.assertRaises(ValueError):
            ledger.append_record(self.path, record(minutes=-1))
        self.assertFalse(self.path.exists())


class SummarizeTests(unittest.TestCase):
    def test_by_arm_counts_and_minutes(self):
        records = [
            ledger.validate_record(record()),
            ledger.validate_record(record(
                task_id="toy-2", vault_result="fail",
                exit_class="CONTEXT_OVERFLOW", minutes=7.5)),
            ledger.validate_record(record(
                arm="F4", batch="b2", minutes=10)),
        ]
        summary = ledger.summarize_by_arm(records)
        self.assertEqual([s["arm"] for s in summary], ["F0", "F4"])
        f0 = summary[0]
        self.assertEqual((f0["runs"], f0["pass"], f0["fail"]),
                         (2, 1, 1))
        self.assertAlmostEqual(f0["pass_rate"], 0.5)
        self.assertAlmostEqual(f0["total_minutes"], 20.0)
        self.assertAlmostEqual(f0["mean_minutes"], 10.0)
        self.assertEqual(f0["distinct_task_ids"], 2)
        self.assertEqual(f0["exit_classes"],
                         {"CLEAN_SUBMIT": 1,
                          "CONTEXT_OVERFLOW": 1})

    def test_empty_summary(self):
        self.assertEqual(ledger.summarize_by_arm([]), [])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "runs.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = ledger.main(argv)
        return code, out.getvalue(), err.getvalue()

    def add_args(self, **overrides):
        values = {
            "--batch": "b1", "--arm": "F0",
            "--config-sha256": SHA, "--task-id": "toy-1",
            "--vault": "pass", "--exit-class": "CLEAN_SUBMIT",
            "--minutes": "12.5",
            "--recorded-at": "2026-12-14T22:40:00Z",
        }
        values.update(overrides)
        argv = ["--file", self.path, "add"]
        for flag, value in values.items():
            argv += [flag, value]
        return argv

    def test_add_list_summarize_round_trip(self):
        code, out, _ = self.run_main(self.add_args())
        self.assertEqual(code, 0)
        self.assertIn("added 1 record", out)
        code, _, _ = self.run_main(self.add_args(
            **{"--task-id": "toy-2", "--vault": "fail",
               "--minutes": "7"}))
        self.assertEqual(code, 0)

        code, out, _ = self.run_main(
            ["--file", self.path, "list"])
        self.assertEqual(code, 0)
        self.assertIn("2 record(s) shown", out)

        code, out, _ = self.run_main(
            ["list", "--file", self.path, "--vault", "fail",
             "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertEqual(len(parsed["records"]), 1)
        self.assertEqual(parsed["records"][0]["task_id"], "toy-2")

        code, out, _ = self.run_main(
            ["--file", self.path, "summarize-by-arm"])
        self.assertEqual(code, 0)
        self.assertIn("F0: runs=2 pass=1 fail=1", out)

    def test_file_flag_before_subcommand_is_honored(self):
        # Regression guard: the subcommand's --file default must
        # not clobber the top-level value.
        code, _, _ = self.run_main(self.add_args())
        self.assertEqual(code, 0)
        self.assertTrue(Path(self.path).exists())

    def test_add_rejects_bad_sha_and_negative_minutes(self):
        code, _, err = self.run_main(
            self.add_args(**{"--config-sha256": "xyz"}))
        self.assertEqual(code, 2)
        self.assertIn("64 hex", err)
        code, _, err = self.run_main(
            self.add_args(**{"--minutes": "-3"}))
        self.assertEqual(code, 2)
        self.assertIn("minutes", err)
        self.assertFalse(Path(self.path).exists())

    def test_list_missing_file_is_error_not_empty(self):
        code, _, err = self.run_main(
            ["--file", self.path, "list"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_malformed_existing_lines_exit_2_but_print(self):
        Path(self.path).write_text(
            json.dumps(record()) + "\nbroken\n", encoding="utf-8")
        code, out, err = self.run_main(
            ["--file", self.path, "summarize-by-arm"])
        self.assertEqual(code, 2)
        self.assertIn("F0: runs=1", out)
        self.assertIn("line 2", err)


if __name__ == "__main__":
    unittest.main()
