"""Tests for batch_timeline.py. Run: python3 -m unittest."""

import json
import tempfile
import unittest
from pathlib import Path

import batch_timeline as tool

RECEIPT = {"steps": [
    {"name": "build llama.cpp", "sec": 600},
    {"name": "download model", "sec": 300},
    {"name": "server load", "sec": 120},
    {"name": "speed test", "sec": 60},
    {"name": "batch run", "sec": 900},
    {"name": "queue wait", "sec": 20},
]}


def bucket(result, name):
    return next(row for row in result["buckets"]
                if row["bucket"] == name)


class BatchTimelineTests(unittest.TestCase):
    def test_buckets_minutes_and_fractions(self):
        result = tool.timeline(RECEIPT)
        self.assertEqual(result["total_seconds"], 2000)
        self.assertEqual(bucket(result, "build")["minutes"], 10.0)
        self.assertEqual(bucket(result, "batch")["minutes"], 15.0)
        self.assertAlmostEqual(
            bucket(result, "build")["fraction"], 0.3)
        self.assertAlmostEqual(
            sum(row["fraction"] for row in result["buckets"]), 1.0)

    def test_unmatched_step_goes_to_other_and_is_named(self):
        result = tool.timeline(RECEIPT)
        self.assertEqual(bucket(result, "other")["seconds"], 20)
        self.assertIn("queue wait", tool.format_report(result))

    def test_keyword_order_specific_beats_generic(self):
        self.assertEqual(tool.bucket_of("download prebuilt"),
                         "download")
        self.assertEqual(tool.bucket_of("server speed test"),
                         "speed test")
        self.assertEqual(tool.bucket_of("load model into server"),
                         "server load")

    def test_same_bucket_steps_add_up(self):
        result = tool.timeline({"steps": [
            {"name": "build a", "sec": 60},
            {"name": "compile b", "sec": 120}]})
        self.assertEqual(bucket(result, "build")["minutes"], 3.0)

    def test_mapping_and_alias_shapes(self):
        result = tool.timeline(
            {"steps": {"build": 600, "batch": {"sec": 600}}})
        self.assertEqual(result["total_seconds"], 1200)
        result = tool.timeline(
            [{"label": "download", "seconds": 60},
             {"phase": "batch", "minutes": 2}])
        self.assertEqual(result["total_seconds"], 180)
        result = tool.timeline(
            {"timeline": [{"step": "build", "elapsed_sec": 30}]})
        self.assertEqual(bucket(result, "build")["seconds"], 30)

    def test_zero_total_fractions_are_zero(self):
        result = tool.timeline(
            {"steps": [{"name": "build", "sec": 0}]})
        self.assertEqual(bucket(result, "build")["fraction"], 0.0)
        self.assertIn("total", tool.format_report(result))

    def test_bad_shapes_raise(self):
        for bad in ({}, {"steps": []}, {"steps": 42},
                    {"steps": [{"name": "build"}]},
                    {"steps": [{"name": "build", "sec": -5}]},
                    {"steps": ["build"]}):
            with self.assertRaises(ValueError):
                tool.timeline(bad)

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(json.dumps(RECEIPT))
            self.assertEqual(tool.main([str(path)]), 0)
            self.assertEqual(tool.main([str(path), "--json"]), 0)
            path.write_text('{"steps": 42}')
            self.assertEqual(tool.main([str(path)]), 2)
        self.assertEqual(tool.main(["/nope.json"]), 2)



class TestQueue12Crosschecks(unittest.TestCase):
    """Edge cases from the queue 12 review (job 22)."""

    def test_doc36_minutes_shape(self):
        # Sanitized shape only: batch minutes 43, 51, 90, 75.
        result = tool.timeline({"steps": [
            {"name": f"batch T{i}", "minutes": minutes}
            for i, minutes in enumerate((43, 51, 90, 75), 1)]})
        self.assertEqual(result["total_minutes"], 259.0)
        self.assertEqual(bucket(result, "batch")["fraction"], 1.0)

    def test_snake_and_hyphen_labels_bucket(self):
        self.assertEqual(tool.bucket_of("server_load"),
                         "server load")
        self.assertEqual(tool.bucket_of("warm-up"), "server load")
        self.assertEqual(tool.bucket_of("speed_test"),
                         "speed test")
        self.assertEqual(tool.bucket_of("batch_run"), "batch")
        self.assertEqual(tool.bucket_of("load_model"),
                         "server load")

    def test_keyword_lookalikes_stay_other(self):
        for label in ("rebuild", "makefile", "runtime",
                      "taskforce", "downloaded"):
            self.assertEqual(tool.bucket_of(label), "other", label)

    def test_bucket_of_bad_type(self):
        self.assertEqual(tool.bucket_of(None), "other")
        self.assertEqual(tool.bucket_of(42), "other")

    def test_label_newline_cannot_forge_report_lines(self):
        result = tool.timeline({"steps": [
            {"name": "build\nFAKE total 999", "sec": 60}]})
        report = tool.format_report(result)
        self.assertNotIn("\nFAKE", report)
        self.assertIn("\\x0a", report)
        self.assertNotIn("\n", result["steps"][0]["label"])

    def test_label_escape_sequence_is_escaped(self):
        result = tool.timeline({"steps": [
            {"name": "\x1b[31mbuild", "sec": 60}]})
        self.assertNotIn("\x1b", result["steps"][0]["label"])

    def test_unusable_duration_field_does_not_fall_back(self):
        for step in ({"name": "build", "sec": -5, "minutes": 2},
                     {"name": "build", "sec": "600", "minutes": 2},
                     {"name": "build", "sec": True, "minutes": 2},
                     {"name": "build", "sec": float("nan"),
                      "minutes": 2}):
            with self.assertRaises(ValueError):
                tool.timeline({"steps": [step]})

    def test_null_duration_field_falls_back(self):
        result = tool.timeline({"steps": [
            {"name": "build", "sec": None, "minutes": 2}]})
        self.assertEqual(result["total_seconds"], 120.0)

    def test_disagreeing_duration_fields_raise(self):
        with self.assertRaises(ValueError):
            tool.timeline({"steps": [
                {"name": "build", "sec": 60, "seconds": 9999}]})
        result = tool.timeline({"steps": [
            {"name": "build", "sec": 120, "minutes": 2}]})
        self.assertEqual(result["total_seconds"], 120.0)

    def test_overflow_totals_raise_not_inf(self):
        with self.assertRaises(ValueError):
            tool.timeline({"steps": [
                {"name": "build", "minutes": 1e308}]})
        with self.assertRaises(ValueError):
            tool.timeline({"steps": [
                {"name": "build", "sec": 1e308},
                {"name": "batch", "sec": 1e308}]})

    def test_mapping_key_wins_over_inner_name(self):
        result = tool.timeline({"steps": {
            "build": {"name": "batch", "sec": 60}}})
        self.assertEqual(bucket(result, "build")["seconds"], 60)
        self.assertEqual(bucket(result, "batch")["seconds"], 0)

    def test_disagreeing_step_list_keys_raise(self):
        with self.assertRaises(ValueError):
            tool.timeline({
                "steps": [{"name": "build", "sec": 60}],
                "timeline": [{"name": "batch", "sec": 60}]})
        with self.assertRaises(ValueError):
            tool.timeline({
                "steps": 42,
                "timeline": [{"name": "build", "sec": 60}]})

    def test_empty_steps_with_timeline_raises(self):
        with self.assertRaises(ValueError):
            tool.timeline({
                "steps": [],
                "timeline": [{"name": "build", "sec": 60}]})

    def test_duplicate_json_keys_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(
                '{"steps": [{"name": "build", "sec": 60,'
                ' "sec": 9999}]}')
            self.assertEqual(tool.main([str(path)]), 2)

    def test_bom_receipt_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_bytes(
                b"\xef\xbb\xbf" + json.dumps(RECEIPT).encode())
            self.assertEqual(tool.main([str(path)]), 0)

    def test_json_nan_duration_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(
                '{"steps": [{"name": "build", "sec": NaN}]}')
            self.assertEqual(tool.main([str(path)]), 2)

    def test_top_level_bad_types(self):
        for bad in ("x", 42, None, True):
            with self.assertRaises(ValueError):
                tool.timeline(bad)

if __name__ == "__main__":
    unittest.main()
