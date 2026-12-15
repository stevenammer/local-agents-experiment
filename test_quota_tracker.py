#!/usr/bin/env python3
"""Offline tests for quota_tracker.py. All sessions are invented.

Week anchors: 2026-12-14 is a Monday, so the ISO week containing
it runs Mon 2026-12-14 to Mon 2026-12-21 (end exclusive). Limits
in these tests are toy numbers passed in explicitly; the tool
itself doesn't carry any platform limit.
"""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import quota_tracker as qt

HEADER = "start,end,accelerator,platform\n"


def session(start, end, accelerator="T4", platform="kaggle",
            tz=timezone.utc):
    return {
        "start": qt.parse_timestamp(start, tz),
        "end": qt.parse_timestamp(end, tz),
        "accelerator": accelerator,
        "platform": platform,
        "line": 2,
    }


class CsvTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sessions.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text):
        self.path.write_text(text, encoding="utf-8")
        return self.path

    def test_reads_valid_rows_any_column_order(self):
        self.write(
            "platform,accelerator,end,start,notes\n"
            "Kaggle,T4,2026-12-14T11:00:00Z,"
            "2026-12-14T09:00:00Z,hi\n")
        sessions, malformed = qt.read_sessions(
            self.path, timezone.utc)
        self.assertEqual(malformed, [])
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["platform"], "kaggle")
        self.assertEqual(
            (sessions[0]["end"] - sessions[0]["start"])
            .total_seconds(), 7200)

    def test_malformed_rows_reported_with_line_numbers(self):
        self.write(HEADER + "".join([
            "2026-12-14T09:00:00Z,2026-12-14T10:00:00Z,T4,kaggle\n",
            "not-a-time,2026-12-14T10:00:00Z,T4,kaggle\n",
            "2026-12-14T10:00:00Z,2026-12-14T10:00:00Z,T4,kaggle\n",
            "2026-12-14T11:00:00Z,2026-12-14T10:00:00Z,T4,colab\n",
            "2026-12-14T09:00:00Z,2026-12-14T10:00:00Z,,colab\n",
            "2026-12-14T09:00:00Z,2026-12-14T10:00:00Z,T4,\n",
        ]))
        sessions, malformed = qt.read_sessions(
            self.path, timezone.utc)
        self.assertEqual(len(sessions), 1)
        self.assertEqual([m["line"] for m in malformed],
                         [3, 4, 5, 6, 7])
        self.assertIn("end is not after start",
                      malformed[1]["error"])

    def test_missing_header_column_raises(self):
        self.write("start,end,platform\n"
                   "2026-12-14T09:00:00Z,2026-12-14T10:00:00Z,"
                   "kaggle\n")
        with self.assertRaises(ValueError):
            qt.read_sessions(self.path, timezone.utc)

    def test_naive_timestamps_read_in_configured_tz(self):
        eastern = ZoneInfo("America/New_York")
        parsed = qt.parse_timestamp("2026-12-14T09:00:00", eastern)
        self.assertEqual(parsed.utcoffset().total_seconds(),
                         -5 * 3600)
        aware = qt.parse_timestamp("2026-12-14T09:00:00Z", eastern)
        self.assertEqual(aware.utcoffset().total_seconds(), 0)


class WeekMathTests(unittest.TestCase):
    def test_week_start_is_monday(self):
        wednesday = qt.parse_timestamp(
            "2026-12-16T15:00:00Z", timezone.utc)
        self.assertEqual(qt.week_start_of(wednesday, timezone.utc),
                         date(2026, 12, 14))
        sunday = qt.parse_timestamp(
            "2026-12-20T23:00:00Z", timezone.utc)
        self.assertEqual(qt.week_start_of(sunday, timezone.utc),
                         date(2026, 12, 14))

    def test_session_crossing_week_boundary_splits(self):
        # Sun 22:00 to Mon 02:00 UTC: 2 h in each week.
        crossing = session("2026-12-20T22:00:00Z",
                           "2026-12-21T02:00:00Z")
        pieces = list(qt.split_by_week(crossing, timezone.utc))
        self.assertEqual([p[0] for p in pieces],
                         [date(2026, 12, 14), date(2026, 12, 21)])
        hours = [(p[2] - p[1]).total_seconds() / 3600
                 for p in pieces]
        self.assertEqual(hours, [2.0, 2.0])

    def test_timezone_moves_the_boundary(self):
        # Mon 02:00 UTC is still Sunday night in New York, so in
        # that timezone the session sits in the previous week.
        early = session("2026-12-21T02:00:00Z",
                        "2026-12-21T04:00:00Z")
        eastern = ZoneInfo("America/New_York")
        pieces = list(qt.split_by_week(early, eastern))
        self.assertEqual([p[0] for p in pieces],
                         [date(2026, 12, 14)])

    def test_summarize_used_left_and_accelerators(self):
        sessions = [
            session("2026-12-14T09:00:00Z",
                    "2026-12-14T11:30:00Z", "T4", "kaggle"),
            session("2026-12-15T09:00:00Z",
                    "2026-12-15T10:00:00Z", "P100", "kaggle"),
            session("2026-12-15T09:00:00Z",
                    "2026-12-15T13:00:00Z", "T4", "colab"),
        ]
        report = qt.summarize(
            sessions, timezone.utc,
            {"kaggle": 10.0, "colab": 3.0},
            mondays={date(2026, 12, 14)})
        self.assertEqual(len(report), 1)
        week = report[0]
        self.assertEqual(week["week_start"], "2026-12-14")
        self.assertEqual(week["week_end_exclusive"], "2026-12-21")
        by_name = {p["platform"]: p for p in week["platforms"]}
        self.assertAlmostEqual(by_name["kaggle"]["used_hours"],
                               3.5)
        self.assertAlmostEqual(by_name["kaggle"]["hours_left"],
                               6.5)
        self.assertAlmostEqual(
            by_name["kaggle"]["by_accelerator_hours"]["T4"], 2.5)
        # Over the limit: hours_left goes negative, no clamping.
        self.assertAlmostEqual(by_name["colab"]["hours_left"], -1.0)

    def test_no_limit_means_unknown_left_not_assumed(self):
        sessions = [session("2026-12-14T09:00:00Z",
                            "2026-12-14T10:00:00Z")]
        report = qt.summarize(sessions, timezone.utc, {},
                              mondays={date(2026, 12, 14)})
        row = report[0]["platforms"][0]
        self.assertAlmostEqual(row["used_hours"], 1.0)
        self.assertIsNone(row["limit_hours"])
        self.assertIsNone(row["hours_left"])

    def test_configured_platform_shows_at_zero_in_quiet_week(self):
        report = qt.summarize([], timezone.utc, {"kaggle": 10.0},
                              mondays={date(2026, 12, 14)})
        row = report[0]["platforms"][0]
        self.assertEqual(row["used_hours"], 0.0)
        self.assertEqual(row["hours_left"], 10.0)

    def test_all_limit_caps_combined_total(self):
        sessions = [
            session("2026-12-14T09:00:00Z",
                    "2026-12-14T11:00:00Z", platform="kaggle"),
            session("2026-12-14T09:00:00Z",
                    "2026-12-14T10:00:00Z", platform="colab"),
        ]
        report = qt.summarize(sessions, timezone.utc,
                              {"all": 5.0},
                              mondays={date(2026, 12, 14)})
        combined = report[0]["combined"]
        self.assertAlmostEqual(combined["used_hours"], 3.0)
        self.assertAlmostEqual(combined["hours_left"], 2.0)

    def test_overlaps_summed_and_reported(self):
        sessions = [
            session("2026-12-14T09:00:00Z",
                    "2026-12-14T11:00:00Z"),
            session("2026-12-14T10:00:00Z",
                    "2026-12-14T12:00:00Z"),
            session("2026-12-14T13:00:00Z",
                    "2026-12-14T14:00:00Z"),
        ]
        report = qt.summarize(sessions, timezone.utc, {},
                              mondays={date(2026, 12, 14)})
        row = report[0]["platforms"][0]
        # Summed, not merged: 2 + 2 + 1.
        self.assertAlmostEqual(row["used_hours"], 5.0)
        self.assertEqual(row["overlapping_pairs"], 1)
        self.assertAlmostEqual(row["double_counted_hours"], 1.0)

    def test_all_weeks_reports_each_touched_week(self):
        sessions = [session("2026-12-20T22:00:00Z",
                            "2026-12-21T02:00:00Z")]
        report = qt.summarize(sessions, timezone.utc, {})
        self.assertEqual([w["week_start"] for w in report],
                         ["2026-12-14", "2026-12-21"])
        self.assertEqual(
            [w["platforms"][0]["used_hours"] for w in report],
            [2.0, 2.0])


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "quota.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_config(self):
        self.path.write_text(json.dumps({
            "limits_hours": {"Kaggle": 10, "colab": 4.5},
            "timezone": "America/New_York",
        }), encoding="utf-8")
        limits, tz_name = qt.load_config(self.path)
        self.assertEqual(limits, {"kaggle": 10.0, "colab": 4.5})
        self.assertEqual(tz_name, "America/New_York")

    def test_bad_configs_rejected(self):
        for payload in (
                {"limits_hours": {"kaggle": -1}},
                {"limits_hours": {"kaggle": "10"}},
                {"limits_hours": {"kaggle": True}},
                {"limit_hours": {"kaggle": 10}},
                {"limits_hours": [10]},
                [1, 2]):
            self.path.write_text(json.dumps(payload),
                                 encoding="utf-8")
            with self.assertRaises(ValueError, msg=repr(payload)):
                qt.load_config(self.path)
        self.path.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            qt.load_config(self.path)

    def test_parse_cli_limits(self):
        self.assertEqual(
            qt.parse_cli_limits(["kaggle=10", "Colab=2.5"]),
            {"kaggle": 10.0, "colab": 2.5})
        for bad in ("kaggle", "kaggle=", "=10", "kaggle=soon",
                    "kaggle=-2"):
            with self.assertRaises(ValueError, msg=bad):
                qt.parse_cli_limits([bad])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.csv = Path(self.tmp.name) / "sessions.csv"
        self.csv.write_text(HEADER + "".join([
            "2026-12-14T09:00:00Z,2026-12-14T11:00:00Z,"
            "T4,kaggle\n",
            "2026-12-14T09:00:00Z,2026-12-14T10:00:00Z,"
            "T4,colab\n",
        ]), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = qt.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_report_with_cli_limits(self):
        code, out, _ = self.run_main([
            str(self.csv), "--week", "2026-12-16",
            "--limit", "kaggle=10"])
        self.assertEqual(code, 0)
        self.assertIn("kaggle: 2.00 h used of 10.00 h limit; "
                      "8.00 h left", out)
        # Colab has no configured limit: used shows, left doesn't
        # get invented.
        self.assertIn("colab: 1.00 h used; no limit configured",
                      out)
        self.assertIn("ISO week", out)
        self.assertIn("UTC", out)

    def test_config_file_and_cli_override(self):
        config = Path(self.tmp.name) / "quota.json"
        config.write_text(json.dumps(
            {"limits_hours": {"kaggle": 5, "colab": 5}}),
            encoding="utf-8")
        code, out, _ = self.run_main([
            str(self.csv), "--week", "2026-12-14",
            "--config", str(config), "--limit", "kaggle=10",
            "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertEqual(parsed["limits_configured"],
                         {"kaggle": 10.0, "colab": 5.0})
        rows = {p["platform"]: p
                for p in parsed["weeks"][0]["platforms"]}
        self.assertEqual(rows["kaggle"]["hours_left"], 8.0)
        self.assertEqual(rows["colab"]["hours_left"], 4.0)

    def test_malformed_rows_exit_2_but_report(self):
        self.csv.write_text(HEADER + "".join([
            "2026-12-14T09:00:00Z,2026-12-14T11:00:00Z,"
            "T4,kaggle\n",
            "2026-12-14T11:00:00Z,2026-12-14T09:00:00Z,"
            "T4,kaggle\n",
        ]), encoding="utf-8")
        code, out, err = self.run_main(
            [str(self.csv), "--week", "2026-12-14"])
        self.assertEqual(code, 2)
        self.assertIn("2.00 h used", out)
        self.assertIn("line 3", out)
        self.assertIn("malformed", err)

    def test_bad_timezone_and_week_rejected(self):
        code, _, err = self.run_main(
            [str(self.csv), "--timezone", "Mars/Olympus"])
        self.assertEqual(code, 2)
        self.assertIn("unknown timezone", err)
        code, _, err = self.run_main(
            [str(self.csv), "--week", "next monday"])
        self.assertEqual(code, 2)
        self.assertIn("--week", err)

    def test_missing_csv_is_error(self):
        code, _, err = self.run_main(["/nonexistent/sessions.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
