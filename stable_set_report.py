#!/usr/bin/env python3
"""Which tasks never pass, always pass, or flip, across runs.

Usage:
    python3 stable_set_report.py run1.json run2.json run3.json
    python3 stable_set_report.py run1.json run2.json --json

Each input file is one run: a JSON list of records with task
and vault_rc, a JSON object with a "results" / "scores" /
"records" list, a JSON object mapping task to vault_rc, or
JSON lines. The rc key may also be spelled "rc". vault_rc 0 is
a vault pass; any other whole number is a fail; anything else
(null, missing, text, float, boolean) is unknown and is shown
as unknown, never guessed. A task absent from a run is unknown
for that run too, counted separately as missing.

Output uses sanitized T-labels only. If every task in every
run is already a T-label (T1, T2, ...), those labels are kept
and sorted by number. Otherwise tasks are relabeled T1, T2,
... in order of first appearance across the run files, and
real task ids are never printed.

Sets, defined so unknowns cannot inflate a claim:

  always_pass    vault pass in every run, no unknown cells
  never_pass     fail in every run, no unknown cells
  flip           at least one vault pass and at least one
                 fail (unknown cells, if any, are noted)
  indeterminate  only passes plus unknowns, only fails plus
                 unknowns, or all unknown: the runs on hand
                 cannot place the task in a set above, and
                 "never seen to pass" is not "never passes"

A task listed twice in one run with the same verdict counts
as a duplicate and the value stands; listed twice with
conflicting verdicts, that cell becomes unknown and the
conflict is counted. This tool does not pick a winner.

With one run, always/never are one observation deep; the
report flags that. At small n these sets are screening:
signals, not evidence, and runs of the same tasks are not
independent draws.

Exit codes: 0 = report printed, 2 = bad input (unreadable or
malformed file, no runs, or no tasks in any run).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

T_LABEL = re.compile(r"^T(\d+)$")
PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"


class BadInput(Exception):
    pass


def _verdict(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return UNKNOWN
    return PASS if value == 0 else FAIL


def parse_run(text):
    """Record list {task, vault_rc} from one run file's text."""
    stripped = text.strip()
    if not stripped:
        raise BadInput("a run file is empty")
    try:
        data = json.loads(stripped)
    except ValueError:
        records = []
        for line in stripped.splitlines():
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except ValueError:
                raise BadInput("a run file is not valid JSON")
        data = records
    if isinstance(data, dict) and isinstance(data.get("task"), str):
        data = [data]
    if isinstance(data, dict):
        for key in ("results", "scores", "records"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [{"task": task, "vault_rc": rc}
                    for task, rc in data.items()]
    if not isinstance(data, list):
        raise BadInput("a run file has no record list")
    records = []
    for record in data:
        if not isinstance(record, dict) \
                or not isinstance(record.get("task"), str) \
                or not record["task"]:
            raise BadInput("a record has no usable task field")
        rc = record["vault_rc"] if "vault_rc" in record \
            else record.get("rc")
        records.append((record["task"], _verdict(rc)))
    return records


def report(runs):
    """Stable sets for a list of runs (each a record list)."""
    if not runs:
        raise BadInput("no runs")
    order = []
    for run in runs:
        for task, _v in run:
            if task not in order:
                order.append(task)
    if not order:
        raise BadInput("no tasks in any run")
    if all(T_LABEL.match(task) for task in order):
        labels = {task: task for task in order}
        order.sort(key=lambda t: int(T_LABEL.match(t).group(1)))
    else:
        labels = {task: f"T{i + 1}"
                  for i, task in enumerate(order)}
    duplicates = conflicts = 0
    per_task = {}
    for task in order:
        cells = []
        for run in runs:
            verdicts = [v for t, v in run if t == task]
            if not verdicts:
                cells.append("missing")
            elif len(set(verdicts)) == 1:
                duplicates += len(verdicts) - 1
                cells.append(verdicts[0])
            else:
                conflicts += 1
                cells.append(UNKNOWN)
        passes = cells.count(PASS)
        fails = cells.count(FAIL)
        unknown = cells.count(UNKNOWN)
        missing = cells.count("missing")
        if passes and fails:
            group = "flip"
        elif passes and not unknown and not missing:
            group = "always_pass"
        elif fails and not unknown and not missing:
            group = "never_pass"
        else:
            group = "indeterminate"
        per_task[labels[task]] = {
            "group": group, "pass": passes, "fail": fails,
            "unknown": unknown, "missing": missing,
            "cells": cells,
        }
    sets = {name: [label for label in
                   (labels[t] for t in order)
                   if per_task[label]["group"] == name]
            for name in ("always_pass", "never_pass", "flip",
                         "indeterminate")}
    caveats = [
        "sets at small n are screening: signals, not evidence",
        "runs repeat the same tasks, so cells are not "
        "independent draws",
        "indeterminate means the runs on hand cannot place "
        "the task; it is not a soft never-pass",
    ]
    if len(runs) == 1:
        caveats.append(
            "only one run: always_pass and never_pass are one "
            "observation deep")
    return {
        "runs": len(runs),
        "tasks": len(order),
        "sets": sets,
        "per_task": per_task,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "caveats": caveats,
    }


def format_report(result):
    lines = [f"runs: {result['runs']}  tasks: {result['tasks']}"]
    for name in ("always_pass", "never_pass", "flip",
                 "indeterminate"):
        labels = result["sets"][name]
        lines.append(f"{name}: {', '.join(labels) or 'none'}")
    for label, info in result["per_task"].items():
        lines.append(
            f"{label}: {info['group']} pass={info['pass']} "
            f"fail={info['fail']} unknown={info['unknown']} "
            f"missing={info['missing']}")
    if result["duplicates"]:
        lines.append(f"flag: duplicate records x"
                     f"{result['duplicates']} (same verdict)")
    if result["conflicts"]:
        lines.append(f"flag: conflicting duplicate cells x"
                     f"{result['conflicts']} (shown unknown)")
    lines.extend(f"caveat: {c}" for c in result["caveats"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Tasks that always pass, never pass, or "
                    "flip across runs, as sanitized T-labels.")
    parser.add_argument("runs", nargs="+",
                        help="one score file per run")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    runs = []
    for name in args.runs:
        try:
            text = Path(name).read_text(encoding="utf-8")
        except OSError:
            print("error: a run file is unreadable",
                  file=sys.stderr)
            return 2
        try:
            runs.append(parse_run(text))
        except BadInput as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
    try:
        result = report(runs)
    except BadInput as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json
          else format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
