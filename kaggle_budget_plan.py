#!/usr/bin/env python3
"""Do planned batches fit this week's GPU limit, and in what order?

Usage:
    python3 kaggle_budget_plan.py quota.json \\
        --batch v5-control=90 --batch v6=75
    python3 kaggle_budget_plan.py quota.json 90 75 \\
        --limit-hours 30
    python3 kaggle_budget_plan.py quota.json \\
        --batch v5-control=90 --config quota_config.json

The first argument is quota_tracker.py output saved as JSON
(its --json form). The shape read here is the real one from
that tool: a top-level object with "limits_configured" and
"weeks", where each week has "week", "week_start", and
"platforms", and each platform row has "platform",
"used_hours", "limit_hours" (or null), and "hours_left"
(or null). Only the chosen week's row for the chosen platform
is used. With several weeks and no --week, the last week in
the file is used and the output says so; --week accepts either
the week label (for example 2026-W51) or its week_start date.

Planned batches are minutes each, given as name=minutes or as
bare minutes (named batch1, batch2, and so on). The order
they're given in is treated as priority order and isn't
rearranged: the plan walks that order, marks each batch as
fitting or not against what's left, and defers the ones that
don't fit, in the same order, for a later week. A later,
smaller batch can still fit after a bigger one was deferred;
that's shown rather than smoothed over, because skipping ahead
is a decision the reader should see. This tool doesn't know
which batch matters most, so it doesn't invent a ranking.

The weekly limit is never hardcoded, because this tool doesn't
know your account's quota and won't invent one. It comes from,
in order: --limit-hours, a --config JSON file in
quota_tracker.py's config shape ({"limits_hours": {"kaggle":
HOURS}}), or the limit already recorded in the quota_tracker
output (limits_configured, or the platform row's limit_hours).
If none of those gives a limit, the tool exits 2 and says so.
The platform defaults to kaggle, since that's what this tool
is for; --platform changes it. Used hours come from the quota
output unless --used-hours overrides them, for example when a
session finished after the quota file was written. If the
quota output has no row for the platform in the chosen week
and no --used-hours is given, that's an error too, since
assuming zero would invent headroom.

Batch minutes are estimates the caller supplies; the plan is
only as good as those estimates, and the output says so.

Exit codes: 0 when a plan was printed (whether or not
everything fits, since this is a planning tool, not a gate),
2 on bad input or a missing limit.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def _check_number(value, name, minimum=0.0):
    if isinstance(value, bool) \
            or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value < minimum:
        raise ValueError(
            f"{name} must be a finite number >= {minimum:g}, "
            f"got {value!r}")
    return float(value)


def parse_batches(specs):
    """[(name, minutes)] from name=minutes or bare minutes."""
    batches = []
    for index, spec in enumerate(specs, start=1):
        name, sep, value = str(spec).partition("=")
        if not sep:
            name, value = f"batch{index}", spec
        name = name.strip()
        if not name:
            raise ValueError(f"batch spec has no name: {spec!r}")
        try:
            minutes = float(value)
        except (TypeError, ValueError):
            raise ValueError(
                f"batch minutes must be a number, got "
                f"{spec!r}") from None
        _check_number(minutes, f"minutes for batch {name!r}")
        if minutes == 0:
            raise ValueError(
                f"batch {name!r} is 0 minutes; that's not a "
                f"plan, it's a typo")
        batches.append((name, minutes))
    if not batches:
        raise ValueError("no planned batches given")
    return batches


def load_quota(path):
    """Parsed quota_tracker --json output, shape-checked lightly."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(
            f"{path} isn't valid JSON: {error}") from None
    if not isinstance(data, dict) \
            or not isinstance(data.get("weeks"), list):
        raise ValueError(
            f"{path} doesn't look like quota_tracker --json "
            f"output: expected an object with a weeks list")
    return data


def pick_week(quota, week=None):
    """(week row, note) for the requested or last week."""
    weeks = quota["weeks"]
    if not weeks:
        raise ValueError(
            "quota output has no weeks; there's no used-hours "
            "figure to plan against")
    if week is None:
        note = ("last week in the quota file" if len(weeks) > 1
                else "the only week in the quota file")
        return weeks[-1], note
    for row in weeks:
        if week in (row.get("week"), row.get("week_start")):
            return row, "week chosen with --week"
    known = ", ".join(str(r.get("week")) for r in weeks)
    raise ValueError(
        f"week {week!r} isn't in the quota output "
        f"(weeks present: {known})")


def platform_row(week_row, platform):
    for row in week_row.get("platforms") or []:
        if isinstance(row, dict) \
                and row.get("platform") == platform:
            return row
    return None


def config_limit(path, platform):
    """Limit from a quota_tracker-style config file, or None."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(
            f"config {path} isn't valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise ValueError(f"config {path} must be a JSON object")
    limits = data.get("limits_hours", data.get("limits", {}))
    if not isinstance(limits, dict):
        raise ValueError(
            f"config {path}: limits_hours must be an object "
            f"mapping platform to hours")
    if platform not in limits:
        return None
    return _check_number(limits[platform],
                         f"config limit for {platform!r}")


def resolve(quota, platform="kaggle", week=None,
            limit_hours=None, config_path=None, used_hours=None):
    """(used, limit, limit_source, week_row, week_note)."""
    week_row, week_note = pick_week(quota, week)
    row = platform_row(week_row, platform)

    if used_hours is not None:
        used = _check_number(used_hours, "--used-hours")
    elif row is not None and row.get("used_hours") is not None:
        used = _check_number(row["used_hours"],
                             "used_hours in quota output")
    else:
        raise ValueError(
            f"quota output has no used_hours for platform "
            f"{platform!r} in week {week_row.get('week')}; "
            f"pass --used-hours rather than assuming zero")

    if limit_hours is not None:
        return used, _check_number(limit_hours, "--limit-hours"), \
            "--limit-hours argument", week_row, week_note
    if config_path is not None:
        limit = config_limit(config_path, platform)
        if limit is not None:
            return used, limit, f"config file {config_path}", \
                week_row, week_note
    configured = quota.get("limits_configured") or {}
    if isinstance(configured, dict) \
            and configured.get(platform) is not None:
        return used, _check_number(
            configured[platform], "limits_configured in quota "
            "output"), "limits_configured in the quota output", \
            week_row, week_note
    if row is not None and row.get("limit_hours") is not None:
        return used, _check_number(
            row["limit_hours"], "limit_hours in quota output"), \
            "limit_hours in the quota output", week_row, week_note
    raise ValueError(
        f"no weekly limit for {platform!r} was given: pass "
        f"--limit-hours, a --config file with limits_hours, or "
        f"use quota output that records a limit. This tool "
        f"won't invent a quota number.")


def plan(batches, used_hours, limit_hours):
    """Fit batches, in given order, against what's left."""
    remaining_minutes = (limit_hours - used_hours) * 60.0
    entries = []
    deferred = []
    for name, minutes in batches:
        if minutes <= remaining_minutes:
            remaining_minutes -= minutes
            entries.append({
                "name": name, "minutes": minutes, "fits": True,
                "remaining_minutes_after": remaining_minutes,
            })
        else:
            entries.append({
                "name": name, "minutes": minutes, "fits": False,
                "remaining_minutes_after": remaining_minutes,
            })
            deferred.append(name)
    return {
        "used_hours": used_hours,
        "limit_hours": limit_hours,
        "remaining_minutes_before":
            (limit_hours - used_hours) * 60.0,
        "remaining_minutes_after": remaining_minutes,
        "entries": entries,
        "deferred": deferred,
        "all_fit": not deferred,
    }


def format_report(result, platform, week_row, week_note,
                  limit_source):
    lines = [
        f"platform {platform}, week {week_row.get('week')} "
        f"(starting {week_row.get('week_start')}; {week_note})",
        f"used {result['used_hours']:.2f} h of "
        f"{result['limit_hours']:.2f} h weekly limit "
        f"(limit from {limit_source}); "
        f"{result['remaining_minutes_before']:.0f} minutes "
        f"left before planned batches",
        "order to run (the order given, treated as priority):",
    ]
    for position, entry in enumerate(result["entries"], start=1):
        if entry["fits"]:
            lines.append(
                f"  {position}. {entry['name']}: "
                f"{entry['minutes']:g} minutes, fits; "
                f"{entry['remaining_minutes_after']:.0f} "
                f"minutes left after it")
        else:
            lines.append(
                f"  {position}. {entry['name']}: "
                f"{entry['minutes']:g} minutes, doesn't fit "
                f"in the {entry['remaining_minutes_after']:.0f} "
                f"minutes left at its turn; defer it")
    if result["all_fit"]:
        lines.append(
            f"all planned batches fit, with "
            f"{result['remaining_minutes_after']:.0f} minutes "
            f"to spare")
    else:
        lines.append(
            "not everything fits; deferred, in order: "
            + ", ".join(result["deferred"]))
    lines.append(
        "batch minutes are caller-supplied estimates; the "
        "plan is only as good as those estimates")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check planned batches against the weekly "
                    "GPU limit recorded in quota_tracker "
                    "output or config.")
    parser.add_argument("quota",
                        help="quota_tracker --json output file")
    parser.add_argument("batches", nargs="*", metavar="BATCH",
                        help="planned batches as name=minutes "
                             "or bare minutes, in priority "
                             "order")
    parser.add_argument("--batch", action="append",
                        dest="batch_flags", metavar="NAME=MINUTES",
                        help="planned batch; repeatable, runs "
                             "after any positional batches")
    parser.add_argument("--platform", default="kaggle",
                        help="platform to plan for "
                             "(default kaggle)")
    parser.add_argument("--week",
                        help="week label or week_start date "
                             "(default: last week in the file)")
    parser.add_argument("--limit-hours", type=float,
                        help="weekly limit in hours; overrides "
                             "config and quota output")
    parser.add_argument("--config",
                        help="JSON config with limits_hours, "
                             "in quota_tracker.py's shape")
    parser.add_argument("--used-hours", type=float,
                        help="override used hours from the "
                             "quota output")
    args = parser.parse_args(argv)
    try:
        batches = parse_batches(
            list(args.batches) + list(args.batch_flags or []))
        quota = load_quota(args.quota)
        used, limit, source, week_row, week_note = resolve(
            quota, platform=args.platform.lower(), week=args.week,
            limit_hours=args.limit_hours,
            config_path=args.config, used_hours=args.used_hours)
        result = plan(batches, used, limit)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(format_report(
        result, args.platform.lower(), week_row, week_note,
        source))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
