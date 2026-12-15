#!/usr/bin/env python3
"""Tests for report_by_repo.py. Run: python3 -m unittest test_report_by_repo -v"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import report_by_repo as report

HEADER = "ts,task,repo,lane,outcome,rescued_by,minutes,session_id,tokens_json,gate,note"


def tokens_json(total_input=100, cache_write=10, cache_read=1000, output=50, **extra):
    data = {
        "input_tokens": total_input,
        "cache_creation_input_tokens": cache_write,
        "cache_read_input_tokens": cache_read,
        "output_tokens": output,
    }
    data.update(extra)
    # csv quoting: wrap in quotes and double the inner quotes
    return '"' + json.dumps(data).replace('"', '""') + '"'


def route_row(task, repo="repo-a", lane="claude", outcome="pass", rescued_by="",
              session_id="sess-1", tokens=None, ts="2026-12-14T10:00:00"):
    if tokens is None:
        tokens = tokens_json()
    return ",".join([ts, task, repo, lane, outcome, rescued_by, "5",
                     session_id, tokens, "pytest", ""])


class EmptyInputTests(unittest.TestCase):
    def test_no_input_at_all(self):
        out = report.build_report()
        self.assertIn("| Repo | Lane | Tasks |", out)
        self.assertIn("No tasks.", out)
        self.assertIn("## Retries (earlier rows, not counted)", out)
        self.assertIn("None.", out)

    def test_empty_strings_and_header_only(self):
        self.assertIn("No tasks.", report.build_report("", ""))
        self.assertIn("No tasks.", report.build_report(HEADER + "\n", "\n\n"))

    def test_cli_no_args_is_empty_report_not_error(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc = report.main([])
        self.assertEqual(rc, 0)
        self.assertIn("No tasks.", stdout.getvalue())

    def test_cli_missing_file_is_error(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc = report.main(["--routes", "/nonexistent/routes.csv"])
        self.assertEqual(rc, 2)
        self.assertIn("no such file", stderr.getvalue())


class GroupingTests(unittest.TestCase):
    def test_per_repo_and_lane_table(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", repo="repo-a", lane="claude", outcome="pass"),
            route_row("t2", repo="repo-a", lane="claude", outcome="fail",
                      rescued_by="claude"),
            route_row("t3", repo="repo-a", lane="local", outcome="pass",
                      session_id="", tokens=""),
            route_row("t4", repo="repo-b", lane="claude", outcome="partial"),
        ])
        out = report.build_report(routes_text=routes)
        # repo-a/claude: 2 tasks, 1 accepted, failure tokens still count,
        # so (1160 + 1160) / 1 = 2,320. One rescued.
        self.assertIn("| repo-a | claude | 2 | 1 | 50.0% | 2,320 | 1 |", out)
        # local lane with no session: known zero subscription tokens.
        self.assertIn("| repo-a | local | 1 | 1 | 100.0% | 0 | 0 |", out)
        # partial isn't accepted, so no denominator.
        self.assertIn("| repo-b | claude | 1 | 0 | 0.0% | n/a | 0 |", out)

    def test_groups_sorted_by_repo_then_lane(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", repo="zeta", lane="local", session_id="", tokens=""),
            route_row("t2", repo="alpha", lane="local", session_id="", tokens=""),
            route_row("t3", repo="alpha", lane="claude"),
        ])
        out = report.build_report(routes_text=routes)
        self.assertLess(out.index("| alpha | claude |"), out.index("| alpha | local |"))
        self.assertLess(out.index("| alpha | local |"), out.index("| zeta | local |"))

    def test_tokens_are_four_v1_totals_only(self):
        # A bogus "total" must not leak into the sum: 100+10+1000+50 = 1160.
        routes = "\n".join([
            HEADER,
            route_row("t1", tokens=tokens_json(total=999999, calls=3, session="x")),
        ])
        out = report.build_report(routes_text=routes)
        self.assertIn("| repo-a | claude | 1 | 1 | 100.0% | 1,160 | 0 |", out)

    def test_fractional_tokens_per_accepted(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", tokens=tokens_json(10, 0, 0, 0)),
            route_row("t2", tokens=tokens_json(15, 0, 0, 0)),
        ])
        out = report.build_report(routes_text=routes)
        self.assertIn("| repo-a | claude | 2 | 2 | 100.0% | 12.5 | 0 |", out)

    def test_pipe_in_repo_name_is_escaped(self):
        routes = "\n".join([HEADER, route_row("t1", repo="a|b")])
        out = report.build_report(routes_text=routes)
        self.assertIn(r"| a\|b | claude |", out)


class UnknownTokensTests(unittest.TestCase):
    def test_claude_row_without_tokens_is_na_not_zero(self):
        routes = "\n".join([HEADER, route_row("t1", tokens="")])
        out = report.build_report(routes_text=routes)
        self.assertIn("| repo-a | claude | 1 | 1 | 100.0% | n/a | 0 |", out)

    def test_session_present_but_tokens_missing_is_unknown_even_for_local(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", lane="local", session_id="sess-9", tokens=""),
        ])
        out = report.build_report(routes_text=routes)
        self.assertIn("| repo-a | local | 1 | 1 | 100.0% | n/a | 0 |", out)

    def test_malformed_tokens_json_is_unknown(self):
        routes = "\n".join([HEADER, route_row("t1", tokens='"not json"')])
        out = report.build_report(routes_text=routes)
        self.assertIn("| n/a |", out)

    def test_negative_token_value_is_unknown(self):
        self.assertIsNone(report.token_total({"input_tokens": -5}))
        self.assertIsNone(report.token_total({"total": 10}))
        self.assertIsNone(report.token_total("nope"))
        self.assertEqual(report.token_total({"output_tokens": 7}), 7)


class DuplicateTests(unittest.TestCase):
    def test_routes_last_row_wins_earlier_listed_as_retry(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", outcome="fail", ts="2026-12-14T09:00:00"),
            route_row("t2", outcome="pass"),
            route_row("t1", outcome="pass", rescued_by="claude",
                      ts="2026-12-14T11:00:00"),
        ])
        out = report.build_report(routes_text=routes)
        # Only the final t1 plus t2 count: 2 tasks, both pass, 1 rescued.
        self.assertIn("| repo-a | claude | 2 | 2 | 100.0% | 1,160 | 1 |", out)
        self.assertIn("- t1 (routes): repo-a/claude outcome=fail ts=2026-12-14T09:00:00", out)

    def test_three_rows_two_retries(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", outcome="fail"),
            route_row("t1", outcome="partial"),
            route_row("t1", outcome="pass"),
        ])
        out = report.build_report(routes_text=routes)
        self.assertIn("| repo-a | claude | 1 | 1 | 100.0% | 1,160 | 0 |", out)
        self.assertEqual(out.count("- t1 (routes):"), 2)

    def test_receipts_last_line_wins(self):
        receipts = "\n".join([
            "t1 model=sonnet vault_rc=1 minutes=3 session=s1 patch_lines=0",
            "t1 model=sonnet vault_rc=0 minutes=4 session=s2 patch_lines=9",
        ])
        out = report.build_report(receipts_text=receipts,
                                  meter_lookup=lambda sid: 200)
        self.assertIn("| (unknown) | sonnet | 1 | 1 | 100.0% | 200 | 0 |", out)
        self.assertIn("- t1 (receipts): (unknown)/sonnet outcome=fail", out)


class ReceiptsTests(unittest.TestCase):
    def test_receipt_only_tasks_grouped_by_model(self):
        receipts = "\n".join([
            "oss-task model=sonnet vault_rc=0 minutes=0 session=aaa patch_lines=13",
            "effort-task model=sonnet vault_rc=2 minutes=0 session=bbb patch_lines=21",
        ])
        meters = {"aaa": 32557, "bbb": 45552}
        out = report.build_report(receipts_text=receipts,
                                  meter_lookup=meters.get)
        # Both tasks' tokens over the one accepted change.
        self.assertIn("| (unknown) | sonnet | 2 | 1 | 50.0% | 78,109 | 0 |", out)

    def test_receipt_without_meter_file_is_na(self):
        receipts = "t1 model=sonnet vault_rc=0 minutes=0 session=aaa patch_lines=13"
        out = report.build_report(receipts_text=receipts,
                                  meter_lookup=lambda sid: None)
        self.assertIn("| (unknown) | sonnet | 1 | 1 | 100.0% | n/a | 0 |", out)

    def test_receipt_missing_vault_rc_is_not_a_pass(self):
        receipts = "t1 model=sonnet minutes=0 session=aaa"
        out = report.build_report(receipts_text=receipts,
                                  meter_lookup=lambda sid: 100)
        self.assertIn("| (unknown) | sonnet | 1 | 0 | 0.0% | n/a | 0 |", out)

    def test_receipt_repo_and_lane_keys_honoured(self):
        receipts = "t1 repo=myrepo lane=local model=whatever vault_rc=0"
        out = report.build_report(receipts_text=receipts)
        self.assertIn("| myrepo | local | 1 | 1 | 100.0% | 0 | 0 |", out)


class MergeTests(unittest.TestCase):
    def test_same_task_in_both_sources_is_not_a_retry(self):
        routes = "\n".join([
            HEADER,
            route_row("t1", repo="repo-a", lane="claude", outcome="pass", tokens=""),
        ])
        receipts = "t1 model=sonnet vault_rc=0 minutes=0 session=aaa patch_lines=13"
        out = report.build_report(routes_text=routes, receipts_text=receipts,
                                  meter_lookup=lambda sid: 500)
        # Routes row wins for repo/lane, receipt fills the missing tokens.
        self.assertIn("| repo-a | claude | 1 | 1 | 100.0% | 500 | 0 |", out)
        self.assertIn("None.", out)

    def test_routes_tokens_win_over_receipt_tokens(self):
        routes = "\n".join([HEADER, route_row("t1")])  # 1160 tokens
        receipts = "t1 model=sonnet vault_rc=0 session=aaa"
        out = report.build_report(routes_text=routes, receipts_text=receipts,
                                  meter_lookup=lambda sid: 500)
        self.assertIn("| 1,160 |", out)


class CliTests(unittest.TestCase):
    def test_cli_reads_routes_receipts_and_sibling_meter_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "routes.csv").write_text(
                "\n".join([HEADER, route_row("t1", tokens="")]) + "\n",
                encoding="utf-8")
            (folder / "s7.tsv").write_text(
                "t1 model=sonnet vault_rc=0 minutes=0 session=aaa patch_lines=13\n"
                "t2 model=sonnet vault_rc=0 minutes=0 session=bbb patch_lines=21\n",
                encoding="utf-8")
            (folder / "aaa.meter.json").write_text(json.dumps({
                "session": "aaa", "input_tokens": 8,
                "cache_creation_input_tokens": 4488,
                "cache_read_input_tokens": 27499, "output_tokens": 562,
                "calls": 4, "files": 1, "total": 32557}), encoding="utf-8")
            (folder / "bbb.meter.json").write_text(json.dumps({
                "session": "bbb", "input_tokens": 10,
                "cache_creation_input_tokens": 4809,
                "cache_read_input_tokens": 39692, "output_tokens": 1041,
                "calls": 5, "files": 1, "total": 45552}), encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                rc = report.main([str(folder / "routes.csv"), str(folder / "s7.tsv")])
            self.assertEqual(rc, 0)
            out = stdout.getvalue()
            self.assertIn("| repo-a | claude | 1 | 1 | 100.0% | 32,557 | 0 |", out)
            self.assertIn("| (unknown) | sonnet | 1 | 1 | 100.0% | 45,552 | 0 |", out)

    def test_cli_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.md"
            rc = report.main(["--output", str(target)])
            self.assertEqual(rc, 0)
            self.assertIn("No tasks.", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
