#!/usr/bin/env python3
"""Weekly Kaggle and Colab accelerator hours from a session CSV.

Usage:
    python3 quota_tracker.py sessions.csv --limit kaggle=30 \
        --limit colab=10
    python3 quota_tracker.py sessions.csv --config quota.json \
        --week 2026-12-14 --timezone America/New_York
    python3 quota_tracker.py sessions.csv --config quota.json \
        --all-weeks --json

The CSV needs a header row with start, end, accelerator, and
platform columns (any order, extra columns ignored). Times are
ISO 8601, for example 2026-12-14T09:00:00-05:00 or with a Z
suffix. A timestamp with no offset is read in the configured
timezone; that assumption is stated in the output so it can't
pass unnoticed. Ambiguous or nonexistent local times around a
daylight saving change aren't detected; that's UNTESTED territory
and the safe move is to log offsets.

A week is an ISO week: Monday 00:00 local time in the configured
timezone up to the next Monday 00:00. The default timezone is
UTC; set --timezone or the config file's "timezone" key to change
it. Sessions crossing a week boundary are split at the boundary,
so each part counts in its own week. Durations are real elapsed
time, so a session spanning a daylight saving jump counts the
hours that actually passed.

Limits are never hardcoded, because this tool doesn't know your
account's quota and won't invent one. Give them with repeatable
--limit platform=hours flags and/or a JSON config file:

    {"limits_hours": {"kaggle": 30, "colab": 10},
     "timezone": "America/New_York"}

Command-line limits override config-file limits for the same
platform. A limit keyed "all" (or "*") caps the combined total
across platforms. If a platform has no configured limit, the
report shows hours used and says the limit isn't configured; it
doesn't assume a number, so hours left stays unknown for it.

Overlapping sessions on the same platform are summed, not merged:
two kernels running at once burn quota twice. Overlaps are still
reported (pair count and double-counted hours) because they can
also mean the same session got logged twice, and only you know
which. Malformed rows, including end at or before start, are
reported with line numbers and skipped; the valid rows still
count, but the exit code is 2 so scripts notice.

Exit codes: 0 when clean, 2 for bad arguments, unreadable or
invalid config, a missing CSV header, or any malformed row.
Being over a limit isn't an error and doesn't change the exit
code; this is a measuring tool, not a gate.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import heapq
import json
import math
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

REQUIRED_COLUMNS = ("start", "end", "accelerator", "platform")
ALL_KEYS = ("all", "*")


def parse_timestamp(text, tz):
    """Parse an ISO 8601 timestamp; naive means local to tz."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty timestamp")
    candidate = text.strip()
    if candidate.endswith(("Z", "z")):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError(
            f"not an ISO 8601 timestamp: {text!r}") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed


def read_sessions(path, tz):
    """Return (sessions, malformed) from a session CSV.

    Each session is a dict with aware start and end datetimes,
    accelerator, and platform (lowercased). malformed entries are
    {"line": n, "error": str}; line numbers count the header as
    line 1. Raises ValueError if the header lacks a required
    column, OSError if the file can't be read.
    """
    sessions = []
    malformed = []
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header row")
        header = {name.strip().lower(): name
                  for name in reader.fieldnames if name}
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(
                f"CSV header is missing column(s): "
                f"{', '.join(missing)}")
        for row in reader:
            line = reader.line_num
            try:
                values = {c: (row.get(header[c]) or "").strip()
                          for c in REQUIRED_COLUMNS}
                for column in ("accelerator", "platform"):
                    if not values[column]:
                        raise ValueError(f"{column} is empty")
                start = parse_timestamp(values["start"], tz)
                end = parse_timestamp(values["end"], tz)
                if end <= start:
                    raise ValueError(
                        "end is not after start "
                        f"({values['start']} to {values['end']})")
            except ValueError as error:
                malformed.append({"line": line,
                                  "error": str(error)})
                continue
            sessions.append({
                "start": start,
                "end": end,
                "accelerator": values["accelerator"],
                "platform": values["platform"].lower(),
                "line": line,
            })
    return sessions, malformed


def week_start_of(moment, tz):
    """Monday (a date) of the ISO week containing moment in tz."""
    local_date = moment.astimezone(tz).date()
    return local_date - timedelta(days=local_date.weekday())


def week_bounds(monday, tz):
    """Aware (start, end) datetimes for the week starting monday."""
    start = datetime.combine(monday, time.min, tzinfo=tz)
    end = datetime.combine(monday + timedelta(days=7),
                           time.min, tzinfo=tz)
    return start, end


def split_by_week(session, tz):
    """Yield (monday, clipped_start, clipped_end) per week touched."""
    cursor = session["start"]
    while cursor < session["end"]:
        monday = week_start_of(cursor, tz)
        _, boundary = week_bounds(monday, tz)
        piece_end = min(session["end"], boundary)
        yield monday, cursor, piece_end
        cursor = piece_end


def _overlap_stats(intervals):
    """(overlapping pair count, double-counted seconds).

    intervals are (start, end) aware datetimes. Double-counted
    seconds are total duration minus union duration: the part
    that got counted more than once in the sum.
    """
    if len(intervals) < 2:
        return 0, 0.0
    ordered = sorted(intervals)
    pairs = 0
    active_ends = []
    for start, end in ordered:
        while active_ends and active_ends[0] <= start:
            heapq.heappop(active_ends)
        pairs += len(active_ends)
        heapq.heappush(active_ends, end)
    total = sum((end - start).total_seconds()
                for start, end in ordered)
    union = 0.0
    merged_start, merged_end = ordered[0]
    for start, end in ordered[1:]:
        if start > merged_end:
            union += (merged_end - merged_start).total_seconds()
            merged_start, merged_end = start, end
        else:
            merged_end = max(merged_end, end)
    union += (merged_end - merged_start).total_seconds()
    return pairs, total - union


def summarize(sessions, tz, limits, mondays=None):
    """Weekly usage per platform against limits. Pure function.

    limits maps lowercase platform names (or "all") to hours.
    mondays restricts the report to those week-start dates; None
    means every week any session touches, plus nothing else.
    Platforms with a configured limit appear even at zero hours
    in a requested week, so "hours left" prints for a quiet week.
    """
    weeks = {}
    for session in sessions:
        for monday, piece_start, piece_end in \
                split_by_week(session, tz):
            if mondays is not None and monday not in mondays:
                continue
            week = weeks.setdefault(monday, {})
            entry = week.setdefault(session["platform"], {
                "platform": session["platform"],
                "used_seconds": 0.0,
                "by_accelerator_seconds": {},
                "intervals": [],
                "session_pieces": 0,
            })
            seconds = (piece_end - piece_start).total_seconds()
            entry["used_seconds"] += seconds
            accel = session["accelerator"]
            entry["by_accelerator_seconds"][accel] = \
                entry["by_accelerator_seconds"].get(accel, 0.0) \
                + seconds
            entry["intervals"].append((piece_start, piece_end))
            entry["session_pieces"] += 1
    if mondays is not None:
        for monday in mondays:
            weeks.setdefault(monday, {})

    report = []
    for monday in sorted(weeks):
        start, end = week_bounds(monday, tz)
        iso_year, iso_week, _ = monday.isocalendar()
        platforms = []
        names = sorted(set(weeks[monday])
                       | {k for k in limits if k not in ALL_KEYS})
        for name in names:
            entry = weeks[monday].get(name)
            used = entry["used_seconds"] / 3600 if entry else 0.0
            pairs, double_seconds = _overlap_stats(
                entry["intervals"]) if entry else (0, 0.0)
            limit = limits.get(name)
            platforms.append({
                "platform": name,
                "used_hours": used,
                "limit_hours": limit,
                "hours_left": (limit - used
                               if limit is not None else None),
                "by_accelerator_hours": {
                    accel: seconds / 3600 for accel, seconds
                    in sorted(entry["by_accelerator_seconds"]
                              .items())} if entry else {},
                "session_pieces": entry["session_pieces"]
                if entry else 0,
                "overlapping_pairs": pairs,
                "double_counted_hours": double_seconds / 3600,
            })
        combined = None
        all_limit = next((limits[k] for k in ALL_KEYS
                          if k in limits), None)
        if all_limit is not None:
            used_total = sum(p["used_hours"] for p in platforms)
            combined = {
                "platform": "all",
                "used_hours": used_total,
                "limit_hours": all_limit,
                "hours_left": all_limit - used_total,
            }
        report.append({
            "week": f"{iso_year}-W{iso_week:02d}",
            "week_start": start.date().isoformat(),
            "week_end_exclusive": end.date().isoformat(),
            "platforms": platforms,
            "combined": combined,
        })
    return report


def _validate_limit(name, value, source):
    if isinstance(value, bool) \
            or not isinstance(value, (int, float)):
        raise ValueError(
            f"{source}: limit for {name!r} must be a number "
            f"of hours, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(
            f"{source}: limit for {name!r} must be finite "
            f"and >= 0")
    return float(value)


def load_config(path):
    """Return (limits, timezone_name or None) from a JSON config."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(
            f"config {path} isn't valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise ValueError(f"config {path} must be a JSON object")
    unknown = sorted(set(data)
                     - {"limits_hours", "limits", "timezone"})
    if unknown:
        raise ValueError(
            f"config {path}: unknown key(s) "
            f"{', '.join(unknown)}; expected limits_hours "
            f"and/or timezone")
    raw_limits = data.get("limits_hours", data.get("limits", {}))
    if not isinstance(raw_limits, dict):
        raise ValueError(
            f"config {path}: limits_hours must be an object "
            f"mapping platform to hours")
    limits = {}
    for name, value in raw_limits.items():
        key = str(name).strip().lower()
        if not key:
            raise ValueError(f"config {path}: empty platform name")
        limits[key] = _validate_limit(key, value, f"config {path}")
    tz_name = data.get("timezone")
    if tz_name is not None and not isinstance(tz_name, str):
        raise ValueError(f"config {path}: timezone must be a string")
    return limits, tz_name


def parse_cli_limits(items):
    limits = {}
    for item in items or []:
        name, sep, value = item.partition("=")
        name = name.strip().lower()
        if not sep or not name:
            raise ValueError(
                f"--limit expects platform=hours, got {item!r}")
        try:
            hours = float(value)
        except ValueError:
            raise ValueError(
                f"--limit hours must be a number, got {item!r}"
            ) from None
        limits[name] = _validate_limit(name, hours, "--limit")
    return limits


def _resolve_timezone(name):
    if name is None or name.upper() == "UTC":
        return timezone.utc, "UTC"
    try:
        return ZoneInfo(name), name
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(
            f"unknown timezone {name!r}; use an IANA name like "
            f"America/New_York, or UTC") from None


def format_report(report, tz_name, malformed):
    lines = [
        f"week definition: ISO week, Monday 00:00 to next "
        f"Monday 00:00 in {tz_name}; naive timestamps were read "
        f"as {tz_name} local time",
    ]
    if not report:
        lines.append("no sessions in the reported week(s)")
    for week in report:
        lines.append(
            f"{week['week']} ({week['week_start']} to "
            f"{week['week_end_exclusive']}, end exclusive):")
        if not week["platforms"] and week["combined"] is None:
            lines.append("  no sessions, and no limit is "
                         "configured, so hours left is unknown")
        rows = list(week["platforms"])
        if week["combined"] is not None:
            rows.append(week["combined"])
        for row in rows:
            if row["limit_hours"] is None:
                lines.append(
                    f"  {row['platform']}: "
                    f"{row['used_hours']:.2f} h used; no limit "
                    f"configured, so hours left is unknown "
                    f"(set --limit {row['platform']}=HOURS or a "
                    f"config file)")
            else:
                left = row["hours_left"]
                note = f"{left:.2f} h left" if left >= 0 else \
                    f"{-left:.2f} h over the limit"
                lines.append(
                    f"  {row['platform']}: "
                    f"{row['used_hours']:.2f} h used of "
                    f"{row['limit_hours']:.2f} h limit; {note}")
            for accel, hours in row.get(
                    "by_accelerator_hours", {}).items():
                lines.append(f"    {accel}: {hours:.2f} h")
            if row.get("overlapping_pairs"):
                lines.append(
                    f"    warning: {row['overlapping_pairs']} "
                    f"overlapping session pair(s); "
                    f"{row['double_counted_hours']:.2f} h was "
                    f"counted more than once (summed, not "
                    f"merged; check for double logging)")
    for item in malformed:
        lines.append(f"  malformed row skipped, line "
                     f"{item['line']}: {item['error']}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Weekly accelerator hours used and left, "
                    "against limits you configure.")
    parser.add_argument("csv", help="session CSV path")
    parser.add_argument("--config",
                        help="JSON config with limits_hours "
                             "and optional timezone")
    parser.add_argument("--limit", action="append",
                        metavar="PLATFORM=HOURS",
                        help="weekly limit; repeatable; "
                             "overrides the config file")
    parser.add_argument("--timezone",
                        help="IANA timezone for week boundaries "
                             "and naive timestamps (default UTC, "
                             "or the config file's timezone)")
    parser.add_argument("--week", metavar="YYYY-MM-DD",
                        help="report the ISO week containing "
                             "this date (default: current week)")
    parser.add_argument("--all-weeks", action="store_true",
                        help="report every week sessions touch")
    parser.add_argument("--json", action="store_true",
                        help="print results as JSON")
    args = parser.parse_args(argv)
    if args.week and args.all_weeks:
        parser.error("--week and --all-weeks don't combine")
    try:
        limits = {}
        config_tz = None
        if args.config:
            limits, config_tz = load_config(args.config)
        limits.update(parse_cli_limits(args.limit))
        tz, tz_name = _resolve_timezone(args.timezone or config_tz)
        sessions, malformed = read_sessions(args.csv, tz)
        if args.all_weeks:
            mondays = None
        elif args.week:
            try:
                chosen = date.fromisoformat(args.week)
            except ValueError:
                raise ValueError(
                    f"--week expects YYYY-MM-DD, got "
                    f"{args.week!r}") from None
            mondays = {chosen - timedelta(days=chosen.weekday())}
        else:
            mondays = {week_start_of(datetime.now(timezone.utc),
                                     tz)}
        report = summarize(sessions, tz, limits, mondays)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({
            "timezone": tz_name,
            "week_definition": "ISO week, Monday 00:00 local "
                               "to next Monday 00:00",
            "naive_timestamps_read_as": tz_name,
            "limits_configured": limits,
            "weeks": report,
            "malformed_rows": malformed,
        }, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(report, tz_name, malformed))
    if malformed:
        print(f"warning: {len(malformed)} malformed row(s) "
              f"skipped; totals cover valid rows only",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
