#!/usr/bin/env python3
"""Compare two run_summary JSON outputs, task by task.

Usage:
    python3 batch_compare.py before.json after.json
    python3 batch_compare.py before.json after.json \\
        --label-a v3 --label-b v4

Each input is the run_summary shape: a list of row objects with
task, exit_status, patch_bytes, steps, class, minutes, and pass
(true, false, or null). A {"rows": [...]} wrapper is also
accepted, defensively, since that wrapper costs nothing to allow
and saves a confusing failure if the producer adds one. Rows are
matched by task. A task that appears twice in one input is an
error, because there's no honest way to pick which row counts.

pass = null (or a missing pass key) means the result isn't known
yet. Those tasks are listed as unknown and are excluded from the
discordant pairs; they aren't counted as fails, because that
would invent a result nobody measured.

Overflow counts a row when exit_status is
ContextWindowExceededError, or, if exit_status is missing, when
class starts with OVERFLOW. That's the detection rule, stated
here so the count can be checked against the rows by hand.

The sign-test discordant pairs are b (first input passes, second
fails) and c (first fails, second passes). This tool doesn't
claim significance: at n = 6 it can't, and it prints the
detectable-difference line from power_table.py (copied alongside
this file from queue 6 so the import works standalone) so the
reader sees what a run this size could ever show. The n in that
line is the number of paired tasks with a known pass on both
sides, since unknown tasks can't form a discordant pair.

Exit codes: 0 on success, 2 on bad input.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from power_table import format_detectable, smallest_detectable

OVERFLOW_EXIT_STATUS = "ContextWindowExceededError"


def load_rows(path):
    """Rows from a run_summary JSON file, list or {"rows": [...]}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path} isn't valid JSON: {error}") \
            from None
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        data = data["rows"]
    if not isinstance(data, list):
        raise ValueError(
            f"{path}: expected a list of rows or an object with "
            f"a rows list")
    for index, row in enumerate(data):
        if not isinstance(row, dict):
            raise ValueError(f"{path}: row {index} isn't an object")
        if not isinstance(row.get("task"), str) \
                or not row["task"]:
            raise ValueError(
                f"{path}: row {index} has no task string")
        if "pass" in row and row["pass"] is not None \
                and not isinstance(row["pass"], bool):
            raise ValueError(
                f"{path}: row {index} pass must be true, false, "
                f"or null, got {row['pass']!r}")
    return data


def _by_task(rows, source):
    by_task = {}
    for row in rows:
        task = row["task"]
        if task in by_task:
            raise ValueError(
                f"{source}: task {task!r} appears more than once")
        by_task[task] = row
    return by_task


def is_overflow(row):
    """True when the row ended in a context window overflow."""
    exit_status = row.get("exit_status")
    if isinstance(exit_status, str) and exit_status:
        return exit_status == OVERFLOW_EXIT_STATUS
    klass = row.get("class")
    return isinstance(klass, str) and klass.startswith("OVERFLOW")


def _pass_word(value):
    if value is True:
        return "pass"
    if value is False:
        return "fail"
    return "unknown"


def compare(rows_a, rows_b):
    """Per-task changes plus the summary counts. Pure function."""
    by_a = _by_task(rows_a, "first input")
    by_b = _by_task(rows_b, "second input")
    tasks = sorted(set(by_a) | set(by_b))
    changes = []
    discordant_b = 0  # A passes, B fails (power_table's b)
    discordant_c = 0  # A fails, B passes (power_table's c)
    known_pairs = 0
    unknown = []
    for task in tasks:
        row_a = by_a.get(task)
        row_b = by_b.get(task)
        if row_a is None:
            change = "only in second input"
        elif row_b is None:
            change = "only in first input"
        else:
            pass_a = row_a.get("pass")
            pass_b = row_b.get("pass")
            if pass_a is None or pass_b is None:
                change = "unknown (pass is null on at least " \
                         "one side)"
                unknown.append(task)
            else:
                known_pairs += 1
                if pass_a and not pass_b:
                    change = "pass to fail"
                    discordant_b += 1
                elif not pass_a and pass_b:
                    change = "fail to pass"
                    discordant_c += 1
                elif pass_a:
                    change = "pass on both"
                else:
                    change = "fail on both"
        changes.append({
            "task": task,
            "a": _pass_word(row_a.get("pass")) if row_a else "absent",
            "b": _pass_word(row_b.get("pass")) if row_b else "absent",
            "change": change,
        })
    return {
        "changes": changes,
        "known_pairs": known_pairs,
        "unknown_tasks": unknown,
        "discordant_b": discordant_b,
        "discordant_c": discordant_c,
        "passes_a": sum(1 for r in rows_a if r.get("pass") is True),
        "passes_b": sum(1 for r in rows_b if r.get("pass") is True),
        "rows_a": len(rows_a),
        "rows_b": len(rows_b),
        "overflow_a": sum(1 for r in rows_a if is_overflow(r)),
        "overflow_b": sum(1 for r in rows_b if is_overflow(r)),
    }


def format_report(result, label_a="first", label_b="second",
                  alpha=0.05):
    lines = [f"{label_a} vs {label_b}"]
    for change in result["changes"]:
        lines.append(
            f"  {change['task']}: {change['a']} -> "
            f"{change['b']} ({change['change']})")
    lines.append(
        f"passes: {label_a} {result['passes_a']}/"
        f"{result['rows_a']}, {label_b} {result['passes_b']}/"
        f"{result['rows_b']} (null passes aren't counted as "
        f"passes or fails)")
    lines.append(
        f"overflow rows: {label_a} {result['overflow_a']}, "
        f"{label_b} {result['overflow_b']}")
    lines.append(
        f"discordant pairs: b ({label_a} passes, {label_b} "
        f"fails) = {result['discordant_b']}, c ({label_a} "
        f"fails, {label_b} passes) = {result['discordant_c']}, "
        f"out of {result['known_pairs']} paired tasks with a "
        f"known pass on both sides")
    if result["unknown_tasks"]:
        lines.append(
            "unknown tasks excluded from discordant pairs "
            "(pass is null): "
            + ", ".join(result["unknown_tasks"]))
    lines.append(
        "no significance claim is made here; this is a "
        "screening comparison, and the line below says what "
        "a run this size could detect at best:")
    if result["known_pairs"] >= 1:
        lines.append(format_detectable(smallest_detectable(
            result["known_pairs"], alpha, "two-sided")))
    else:
        lines.append(
            "smallest detectable difference: can't be computed, "
            "since no paired task has a known pass on both sides.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare two run_summary JSON outputs "
                    "task by task, without claiming significance.")
    parser.add_argument("first", help="first run_summary JSON")
    parser.add_argument("second", help="second run_summary JSON")
    parser.add_argument("--label-a", default="first",
                        help="name for the first input")
    parser.add_argument("--label-b", default="second",
                        help="name for the second input")
    parser.add_argument("--alpha", type=float, default=0.05,
                        help="alpha for the detectable-difference "
                             "line (default 0.05, as in "
                             "power_table.py)")
    args = parser.parse_args(argv)
    try:
        result = compare(load_rows(args.first),
                         load_rows(args.second))
        sys.stdout.write(format_report(
            result, args.label_a, args.label_b, args.alpha))
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
