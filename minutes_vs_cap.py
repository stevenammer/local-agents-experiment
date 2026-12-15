#!/usr/bin/env python3
"""Minutes per task against the per-task time cap.

Usage:
    python3 minutes_vs_cap.py run_dir [run_dir ...]
    python3 minutes_vs_cap.py canary-receipt.json [...]
    python3 minutes_vs_cap.py --cap-minutes 25 run_dir

Why: queue 20 (doc 44) job 5. A task that ends near
the time cap may have been cut off rather than finished,
and a run where several tasks sit near the cap is
telling a different story than its pass count alone.
This tool reads receipts and reports minutes per task
against the cap, flagging tasks within 20 percent of
it. Counts and minutes only: no task text, no patch
content, no path printed. Labels are the receipt task
labels, the same labels run_digest.py joins on.

Real format (doc 44, OPENED by the owner; real receipts
are NOT OPENED here, so this tool is UNTESTED against a
real capture and every fixture is synthetic): receipt
canary-receipt.json with keys steps, passed, total_min,
tasks (per task: rc, patch_bytes, minutes), and the
applied flags. Only tasks and total_min are read here.
The tasks container shape isn't opened beyond "per
task", so both a dict keyed by label and a list of
per-task dicts with a task, name, or label field are
accepted, same as run_digest.py; anything else fails
closed. The default cap is 25 minutes, the cap doc 44
names; --cap-minutes overrides it for a run that used
a different one, and the cap in force is printed on
every summary line so a report can't be read against
the wrong cap later.

Flags, defined before anyone reads a real receipt:
  - near_cap: minutes at or above 80 percent of the cap
    and below the cap. At the default cap that's 20.0
    to under 25.0 minutes. The boundary is inclusive at
    80 percent exactly, so 20.0 flags.
  - over_cap: minutes at or above the cap. A task can't
    run past a hard cap, so a value here means the cap
    is soft, the minutes include overhead, or the wrong
    cap was passed. The tool reports it and doesn't
    guess which.
  - unknown: minutes missing or not a number. The line
    still prints, the summary counts it, and the exit
    code is 2, because a receipt with a hole in it
    shouldn't produce a clean-looking report.
Percent of cap prints to one decimal. Headroom prints
as cap minus minutes, negative when over.

Inputs: directories (each searched for
canary-receipt.json at its top level; nested receipts
aren't hunted, because which run a nested receipt
belongs to would be a guess) or receipt files directly,
in argument order. Each input gets one line per task
sorted by label, then one summary line:
    summary: run=<label> tasks=N near_cap=N over_cap=N
    unknown=N total_min=.. cap_minutes=25
    max_minutes=.. mean_minutes=..
The run label is the directory name, or the receipt
file's parent directory name for a file input, since
the receipt file name is the same everywhere. A missing
input, a directory with no receipt, invalid JSON, a
malformed receipt, a duplicate task label, and a
non-positive cap all fail closed with exit 2 and a
plain reason on stderr. Good inputs still print when
another input fails. A self-check line ends the output
and verifies that near, over, clear, and unknown counts
sum to the task count for every input.

Exit codes: 0 = every input read cleanly with all
minutes known, 2 = bad input, unknown minutes, or a
failed self-check. Near-cap and over-cap flags alone
don't fail the run; they're findings, not errors.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RECEIPT_NAME = "canary-receipt.json"
NEAR_FRACTION = 0.8


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def parse_receipt(data):
    """(total_min or None, {label: minutes or None})."""
    if not isinstance(data, dict):
        raise ValueError("receipt isn't a JSON object")
    tasks_raw = data.get("tasks")
    if isinstance(tasks_raw, dict):
        items = list(tasks_raw.items())
    elif isinstance(tasks_raw, list):
        items = []
        for entry in tasks_raw:
            if not isinstance(entry, dict):
                raise ValueError(
                    "receipt tasks list holds a non-object")
            label = None
            for key in ("task", "name", "label"):
                if isinstance(entry.get(key), str) \
                        and entry[key]:
                    label = entry[key]
                    break
            if label is None:
                raise ValueError(
                    "receipt task entry has no task label")
            items.append((label, entry))
    else:
        raise ValueError(
            "receipt tasks isn't an object or a list")
    tasks = {}
    for label, entry in items:
        if not isinstance(label, str) or not label:
            raise ValueError("receipt task label isn't text")
        if label in tasks:
            raise ValueError(
                "receipt lists one task label twice")
        if not isinstance(entry, dict):
            raise ValueError(
                "receipt task entry isn't an object")
        tasks[label] = _number(entry.get("minutes"))
    if not tasks:
        raise ValueError("receipt lists no tasks")
    return _number(data.get("total_min")), tasks


def flag_for(minutes, cap):
    if minutes is None:
        return "unknown"
    if minutes >= cap:
        return "over_cap"
    if minutes >= NEAR_FRACTION * cap:
        return "near_cap"
    return "clear"


def fmt(value):
    if value is None:
        return "unknown"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}"


def report_input(label, total_min, tasks, cap):
    """(lines, counts, failed) for one receipt."""
    lines = []
    counts = {"near_cap": 0, "over_cap": 0,
              "clear": 0, "unknown": 0}
    known = []
    for task in sorted(tasks):
        minutes = tasks[task]
        flag = flag_for(minutes, cap)
        counts[flag] += 1
        if minutes is None:
            lines.append(
                f"{task}: minutes=unknown "
                f"pct_of_cap=unknown headroom=unknown "
                f"flag=unknown")
        else:
            known.append(minutes)
            lines.append(
                f"{task}: minutes={fmt(minutes)} "
                f"pct_of_cap={100 * minutes / cap:.1f} "
                f"headroom={fmt(cap - minutes)} "
                f"flag={flag}")
    mean = sum(known) / len(known) if known else None
    lines.append(
        f"summary: run={label} tasks={len(tasks)} "
        f"near_cap={counts['near_cap']} "
        f"over_cap={counts['over_cap']} "
        f"unknown={counts['unknown']} "
        f"total_min={fmt(total_min)} "
        f"cap_minutes={fmt(cap)} "
        f"max_minutes={fmt(max(known) if known else None)} "
        f"mean_minutes="
        f"{f'{mean:.1f}' if mean is not None else 'unknown'}")
    failed = counts["unknown"] > 0
    consistent = sum(counts.values()) == len(tasks)
    return lines, counts, failed, consistent


def load_input(path):
    """(run label, total_min, tasks) or raise ValueError."""
    if path.is_dir():
        receipt = path / RECEIPT_NAME
        label = path.name or "directory"
        if not receipt.is_file():
            raise ValueError(
                f"{label}: no {RECEIPT_NAME} in directory")
    elif path.is_file():
        receipt = path
        label = path.parent.name or path.stem
    else:
        raise ValueError(f"{path.name}: no such input")
    try:
        data = json.loads(
            receipt.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError,
            json.JSONDecodeError):
        raise ValueError(
            f"{label}: receipt unreadable or invalid JSON")
    total_min, tasks = parse_receipt(data)
    return label, total_min, tasks


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Minutes per task against the cap.")
    parser.add_argument("--cap-minutes", type=float,
                        default=25.0)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args(argv)
    if args.cap_minutes <= 0:
        print("error: cap must be positive",
              file=sys.stderr)
        return 2
    failed = False
    consistent = True
    total_tasks = 0
    totals = {"near_cap": 0, "over_cap": 0,
              "clear": 0, "unknown": 0}
    for path in args.inputs:
        try:
            label, total_min, tasks = load_input(path)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            failed = True
            continue
        lines, counts, input_failed, input_ok = \
            report_input(label, total_min, tasks,
                         args.cap_minutes)
        for line in lines:
            print(line)
        failed = failed or input_failed
        consistent = consistent and input_ok
        total_tasks += len(tasks)
        for key in totals:
            totals[key] += counts[key]
    print(
        f"self_check={'ok' if consistent else 'fail'} "
        f"tasks={total_tasks} near_cap={totals['near_cap']} "
        f"over_cap={totals['over_cap']} "
        f"clear={totals['clear']} "
        f"unknown={totals['unknown']} "
        f"counts_consistent="
        f"{'yes' if consistent else 'no'}")
    if not consistent:
        failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
