#!/usr/bin/env python3
"""Sanitized task-by-run vault pass matrix from run score files.

Usage:
    python3 matrix_report.py run1.json run2.json run3.json run4.json
    python3 matrix_report.py run1.json run2.json --group-a 1 --group-b 2
    python3 matrix_report.py run1.json run2.json --json

Each input file is one run. Columns are R1..Rn in the order the
files are given on the command line, and rows are T1..Tn in the
order tasks first appear across those files. Real task names and
file names are never printed, so the table can be shared as-is.

Input format (defined here; real score files are NOT OPENED, so
this shape is an assumption, marked UNTESTED against a capture).
Any one of these per file:

1. JSON object with a "results" or "scores" list of objects that
   each carry "task" and "vault_rc", e.g.
   {"results": [{"task": "alpha", "vault_rc": 0}, ...]}
2. A bare JSON list of the same objects. The rc key may also be
   spelled "rc".
3. A JSON object mapping task name to rc, e.g. {"alpha": 0}.
4. JSON lines: one {"task": ..., "vault_rc": ...} object per line.
5. CSV or TSV with a header row naming a task column and a
   vault_rc (or rc) column.

vault_rc 0 means vault pass. Any other whole number means the
task did not pass. Anything else is unknown, and it is shown as
unknown rather than guessed at: null, a missing rc key, an empty
string, a non-numeric string, a float, or a boolean. A task that
is missing from a run entirely is also unknown for that run, but
it is counted separately from an unknown rc, because the two
mean different things. If one run lists the same task twice with
the same rc, the duplicate is counted and the value stands. If
the two entries disagree, that cell becomes unknown and the
conflict is counted; this tool doesn't pick a winner.

Per-task pass rate uses known cells only as the denominator, and
the known count is printed next to it, so a rate built on one
known cell can't hide. A task with no known cell gets an
undefined rate and is not put in the never-pass set, because
"never seen to pass" and "never passed" aren't the same claim.

The Jaccard overlap compares two groups of runs. A group's
passing set is the tasks that passed at least once in that group
(the union across its runs, not the intersection). Jaccard is
|A and B| / |A or B|. If both sets are empty the value is 0/0,
so it is reported as undefined, not as 1.0. Groups are 1-based
run numbers, comma separated. With no --group-a/--group-b, the
default split is the first half of the runs against the second
half, and the report says that is what it did; with one run
there is no second group, so the overlap line says so. Groups
may overlap each other, but the report flags it, because shared
runs inflate the overlap.

This is screening at small n: signals, not evidence.

Exit codes: 0 = report printed (unknowns and duplicates are
flagged in the report, they don't change the exit code),
2 = bad input (unreadable or malformed file, no runs, no tasks
in any run, or a group that is empty or out of range).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"
CELL = {PASS: "P", FAIL: ".", UNKNOWN: "?"}


def classify_rc(value):
    """PASS, FAIL, or UNKNOWN for one raw vault_rc value.

    Only a whole number is a verdict: 0 passes, anything else
    fails. Booleans, floats, strings, and null are unknown, even
    a string like "0", because a string rc means the file shape
    isn't the one this tool was told to expect. CSV input is the
    one exception and is converted before it gets here.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return UNKNOWN
    return PASS if value == 0 else FAIL


def _entries_from_objects(items, source):
    entries = []
    for item in items:
        if not isinstance(item, dict) or "task" not in item:
            raise ValueError(
                f"{source}: each result needs a task field")
        if "vault_rc" in item:
            rc = item["vault_rc"]
        elif "rc" in item:
            rc = item["rc"]
        else:
            rc = None
        entries.append((str(item["task"]), classify_rc(rc)))
    return entries


def _entries_from_csv(text, source):
    first = text.splitlines()[0] if text.splitlines() else ""
    delimiter = "\t" if "\t" in first else ","
    rows = list(csv.DictReader(io.StringIO(text),
                               delimiter=delimiter))
    if not rows:
        raise ValueError(f"{source}: no data rows")
    fields = rows[0].keys()
    rc_key = next((k for k in ("vault_rc", "rc") if k in fields),
                   None)
    if "task" not in fields or rc_key is None:
        raise ValueError(
            f"{source}: header needs task and vault_rc columns")
    entries = []
    for row in rows:
        raw = (row.get(rc_key) or "").strip()
        try:
            verdict = classify_rc(int(raw))
        except ValueError:
            verdict = UNKNOWN
        entries.append(((row.get("task") or "").strip(), verdict))
    return entries


def parse_score_text(text, source="score file"):
    """[(task, verdict), ...] from one run's score file text.

    Raises ValueError on a shape it can't read. Error messages
    name the source label only, never a task name or a value.
    """
    stripped = text.strip()
    if not stripped:
        raise ValueError(f"{source}: file is empty")
    try:
        data = json.loads(stripped)
    except ValueError:
        data = None
    if isinstance(data, dict):
        for key in ("results", "scores"):
            if isinstance(data.get(key), list):
                return _entries_from_objects(data[key], source)
        if data and all(not isinstance(v, (dict, list))
                        for v in data.values()):
            return [(str(task), classify_rc(rc))
                    for task, rc in data.items()]
        raise ValueError(
            f"{source}: JSON object needs a results or scores "
            "list, or a task-to-rc mapping")
    if isinstance(data, list):
        return _entries_from_objects(data, source)
    lines = [line for line in stripped.splitlines() if line.strip()]
    if lines and all(line.lstrip().startswith("{") for line in lines):
        items = []
        for line in lines:
            try:
                items.append(json.loads(line))
            except ValueError:
                raise ValueError(
                    f"{source}: a JSON-lines row doesn't parse")
        return _entries_from_objects(items, source)
    return _entries_from_csv(text, source)


def build_matrix(runs):
    """Matrix plus honesty counters from parsed runs.

    runs is a list of [(task, verdict), ...], one list per run.
    Returns a dict; task labels are T1..Tn by first appearance.
    """
    if not runs:
        raise ValueError("no runs given")
    order = []
    seen = set()
    for entries in runs:
        for task, _verdict in entries:
            if task not in seen:
                seen.add(task)
                order.append(task)
    if not order:
        raise ValueError("no tasks in any run")
    labels = {task: f"T{i + 1}" for i, task in enumerate(order)}

    cells = {task: [UNKNOWN] * len(runs) for task in order}
    missing = unknown_rc = duplicates = conflicts = 0
    for run_index, entries in enumerate(runs):
        in_run = {}
        for task, verdict in entries:
            if task in in_run:
                duplicates += 1
                if in_run[task] != verdict:
                    conflicts += 1
                    in_run[task] = UNKNOWN
            else:
                in_run[task] = verdict
        for task in order:
            if task not in in_run:
                missing += 1
            elif in_run[task] == UNKNOWN:
                unknown_rc += 1
            else:
                cells[task][run_index] = in_run[task]
    return {
        "labels": [labels[task] for task in order],
        "cells": [cells[task] for task in order],
        "runs": len(runs),
        "missing_cells": missing,
        "unknown_rc_cells": unknown_rc,
        "duplicate_entries": duplicates,
        "conflicting_duplicates": conflicts,
    }


def parse_group(text, run_count, flag):
    """1-based run numbers from a comma list, as 0-based indexes."""
    indexes = []
    for piece in text.split(","):
        piece = piece.strip()
        if not piece:
            continue
        try:
            number = int(piece)
        except ValueError:
            raise ValueError(
                f"{flag} needs run numbers like 1,2, got a "
                "non-number")
        if not 1 <= number <= run_count:
            raise ValueError(
                f"{flag} run {number} is out of range; there "
                f"are {run_count} run(s)")
        if number - 1 not in indexes:
            indexes.append(number - 1)
    if not indexes:
        raise ValueError(f"{flag} is empty")
    return indexes


def passing_set(matrix, run_indexes):
    """Labels that passed at least once in the given runs."""
    return {label for label, row in zip(matrix["labels"],
                                        matrix["cells"])
            if any(row[i] == PASS for i in run_indexes)}


def jaccard(set_a, set_b):
    """|A and B| / |A or B|, or None when both sets are empty."""
    union = set_a | set_b
    if not union:
        return None
    return len(set_a & set_b) / len(union)


def summarize(matrix, group_a=None, group_b=None):
    """The report as a dict, ready to format or dump as JSON."""
    run_count = matrix["runs"]
    default_split = False
    if group_a is None and group_b is None and run_count >= 2:
        half = run_count // 2
        group_a = list(range(half))
        group_b = list(range(half, run_count))
        default_split = True
    rows = []
    never_pass = []
    no_known = []
    for label, row in zip(matrix["labels"], matrix["cells"]):
        passes = row.count(PASS)
        known = passes + row.count(FAIL)
        rows.append({
            "task": label,
            "cells": [CELL[cell] for cell in row],
            "passes": passes,
            "known": known,
            "pass_rate": (passes / known) if known else None,
        })
        if known and passes == 0:
            never_pass.append(label)
        if not known:
            no_known.append(label)
    overlap = None
    if group_a is not None and group_b is not None:
        set_a = passing_set(matrix, group_a)
        set_b = passing_set(matrix, group_b)
        overlap = {
            "group_a_runs": [i + 1 for i in group_a],
            "group_b_runs": [i + 1 for i in group_b],
            "group_a_passing": sorted(set_a,
                                      key=matrix["labels"].index),
            "group_b_passing": sorted(set_b,
                                      key=matrix["labels"].index),
            "jaccard": jaccard(set_a, set_b),
            "default_split": default_split,
            "groups_overlap": bool(set(group_a) & set(group_b)),
        }
    return {
        "runs": run_count,
        "rows": rows,
        "never_pass": never_pass,
        "no_known_result": no_known,
        "missing_cells": matrix["missing_cells"],
        "unknown_rc_cells": matrix["unknown_rc_cells"],
        "duplicate_entries": matrix["duplicate_entries"],
        "conflicting_duplicates":
            matrix["conflicting_duplicates"],
        "overlap": overlap,
    }


def _label_list(labels):
    return ", ".join(labels) if labels else "none"


def format_report(report):
    run_count = report["runs"]
    width = len(f"R{run_count}")
    header = "     " + " ".join(
        f"R{i + 1}".ljust(width) for i in range(run_count))
    lines = [
        "Screening only: signals, not evidence.",
        "P = vault pass, . = did not pass, ? = unknown "
        "(missing or unreadable rc).",
        header + "   pass rate (known cells)",
    ]
    for row in report["rows"]:
        cells = " ".join(cell.ljust(width)
                         for cell in row["cells"])
        if row["pass_rate"] is None:
            rate = "undefined (0 known cells)"
        else:
            rate = (f"{row['passes']}/{row['known']} = "
                    f"{row['pass_rate']:.0%}")
        lines.append(f"{row['task']:<4} {cells}   {rate}")
    lines.append(f"never pass: {_label_list(report['never_pass'])}")
    if report["no_known_result"]:
        lines.append("no known result in any run (not counted "
                     "as never pass): "
                     + _label_list(report["no_known_result"]))
    flags = []
    if report["missing_cells"]:
        flags.append(f"{report['missing_cells']} missing cell(s)")
    if report["unknown_rc_cells"]:
        flags.append(f"{report['unknown_rc_cells']} cell(s) "
                     "with unknown rc")
    if report["duplicate_entries"]:
        flags.append(f"{report['duplicate_entries']} duplicate "
                     "entr(ies), "
                     f"{report['conflicting_duplicates']} "
                     "conflicting")
    if flags:
        lines.append("flags: " + "; ".join(flags))
    overlap = report["overlap"]
    if overlap is None:
        lines.append("overlap: not computed (one run, so there "
                     "is no second group)")
    else:
        note = " (default first-half/second-half split)" \
            if overlap["default_split"] else ""
        lines.append(
            f"group A runs {overlap['group_a_runs']} passing "
            f"at least once: "
            f"{_label_list(overlap['group_a_passing'])}")
        lines.append(
            f"group B runs {overlap['group_b_runs']} passing "
            f"at least once: "
            f"{_label_list(overlap['group_b_passing'])}")
        if overlap["jaccard"] is None:
            lines.append("Jaccard overlap: undefined (neither "
                         "group passed anything, so it is 0/0, "
                         "not 1.0)" + note)
        else:
            lines.append(
                f"Jaccard overlap: {overlap['jaccard']:.3f}"
                + note)
        if overlap["groups_overlap"]:
            lines.append("flag: the two groups share run(s), "
                         "so the overlap is inflated")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Sanitized T1..Tn by run vault pass matrix "
                    "with pass rates, the never-pass set, and "
                    "Jaccard overlap between two run groups. "
                    "Screening only: signals, not evidence.")
    parser.add_argument("score_files", nargs="+",
                        help="one score file per run, in run "
                             "order")
    parser.add_argument("--group-a",
                        help="1-based run numbers for group A, "
                             "e.g. 1,2")
    parser.add_argument("--group-b",
                        help="1-based run numbers for group B, "
                             "e.g. 3,4")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    if bool(args.group_a) != bool(args.group_b):
        print("error: --group-a and --group-b go together",
              file=sys.stderr)
        return 2
    runs = []
    for index, name in enumerate(args.score_files):
        try:
            text = Path(name).read_text(encoding="utf-8")
            runs.append(parse_score_text(
                text, source=f"run {index + 1} file"))
        except (OSError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
    try:
        matrix = build_matrix(runs)
        group_a = parse_group(args.group_a, len(runs), "--group-a") \
            if args.group_a else None
        group_b = parse_group(args.group_b, len(runs), "--group-b") \
            if args.group_b else None
        report = summarize(matrix, group_a, group_b)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sys.stdout.write(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
