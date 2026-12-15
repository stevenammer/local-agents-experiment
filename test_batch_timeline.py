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


if __name__ == "__main__":
    unittest.main()
