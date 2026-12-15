#!/usr/bin/env python3
"""Split empty patches by how the run ended.

Usage:
    python3 empty_cause_split.py records.json
    python3 empty_cause_split.py records.jsonl --json
    python3 empty_cause_split.py records.csv

One record per run (one task in one run). Input is a JSON list,
a JSON object with a "records" / "results" / "scores" list,
JSON lines, or CSV/TSV with a header row. Fields read:
patch_bytes, exit_code, and optionally submitted (boolean) and
task. Extra fields are ignored. Real task ids are never
printed: a task that is already a T-label (T1, T2, ...) is
printed as-is, anything else is labeled record1, record2, ...
in input order.

Classes, for records whose patch is empty (patch_bytes 0):

  clean-submit-empty  exit_code 0 and no sign the submit was
                      missing. The shape the must-edit block
                      targets.
  error-empty         exit_code nonzero with a submit recorded
                      or no submitted field to say otherwise.
  timeout-empty       no submit recorded: submitted is false,
                      or exit_code is null / absent. The name
                      is the queue's; no-submit is a proxy and
                      can also be an overflow or a crash, so
                      the output says so. When submitted is
                      false the record lands here even if
                      exit_code is nonzero, because a timeout
                      kill also exits nonzero; the overlap is
                      counted and flagged, not hidden.
  unknown-empty       contradictory evidence (exit_code 0 but
                      submitted false), or patch_bytes missing
                      so emptiness itself is unknown. Unknown
                      patch size is never counted as empty.

Non-empty patches are counted as not_empty and excluded from
the split. patch_bytes must be a whole number >= 0 when present
(booleans, floats, and text are bad input, not rounded);
exit_code must be a whole number or null when present.

This is a counting tool. It makes no claim about why a run
ended the way it did, and at small n the counts are screening:
signals, not evidence.

Exit codes: 0 = split printed, 2 = bad input (unreadable or
malformed file, no records, or a field of the wrong type).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

T_LABEL = re.compile(r"^T\d+$")
CLASSES = ("clean_submit_empty", "error_empty", "timeout_empty",
           "unknown_empty", "not_empty")


class BadInput(Exception):
    pass


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _csv_records(text):
    sample = text[:2048]
    delimiter = "\t" if "\t" in sample.splitlines()[0] else ","
    rows = list(csv.DictReader(io.StringIO(text),
                               delimiter=delimiter))
    if not rows or rows[0] is None:
        raise BadInput("no records")
    headers = {h.strip() for h in rows[0] if h}
    if "patch_bytes" not in headers:
        raise BadInput("CSV header has no patch_bytes column")
    records = []
    for row in rows:
        record = {}
        for key, value in row.items():
            if key is None:
                continue
            key, value = key.strip(), (value or "").strip()
            if key in ("patch_bytes", "exit_code"):
                if value == "":
                    record[key] = None
                else:
                    try:
                        record[key] = int(value)
                    except ValueError:
                        raise BadInput(
                            f"{key} is not a whole number")
            elif key == "submitted":
                lowered = value.lower()
                if lowered in ("true", "1", "yes"):
                    record[key] = True
                elif lowered in ("false", "0", "no"):
                    record[key] = False
                elif value != "":
                    raise BadInput("submitted is not a boolean")
            elif key == "task":
                record[key] = value
        records.append(record)
    return records


def parse_records(text):
    """Record list from JSON / JSON lines / CSV text."""
    stripped = text.strip()
    if not stripped:
        raise BadInput("input is empty")
    try:
        data = json.loads(stripped)
    except ValueError:
        lines = [ln for ln in stripped.splitlines() if ln.strip()]
        records = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except ValueError:
                records = None
                break
        if records is not None and all(
                isinstance(r, dict) for r in records):
            return records
        return _csv_records(text)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "results", "scores"):
            if isinstance(data.get(key), list):
                return data[key]
    raise BadInput("no record list found")


def classify(record):
    """(class name, flags) for one validated record."""
    patch_bytes = record.get("patch_bytes")
    exit_code = record.get("exit_code")
    submitted = record.get("submitted")
    if patch_bytes is None:
        return "unknown_empty", ["patch_bytes_missing"]
    if patch_bytes > 0:
        return "not_empty", []
    if submitted is False and exit_code == 0:
        return "unknown_empty", ["exit_0_but_no_submit_recorded"]
    if submitted is False or exit_code is None:
        flags = []
        if submitted is False and _whole(exit_code) \
                and exit_code != 0:
            flags.append("no_submit_and_nonzero_exit")
        return "timeout_empty", flags
    if exit_code == 0:
        return "clean_submit_empty", []
    return "error_empty", []


def split(records):
    """Counts, labels, and flags for a record list."""
    if not records:
        raise BadInput("no records")
    groups = {name: [] for name in CLASSES}
    flag_counts = {}
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise BadInput("a record is not an object")
        patch_bytes = record.get("patch_bytes")
        if patch_bytes is not None and (
                not _whole(patch_bytes) or patch_bytes < 0):
            raise BadInput(
                "patch_bytes is not a whole number >= 0")
        exit_code = record.get("exit_code")
        if exit_code is not None and not _whole(exit_code):
            raise BadInput("exit_code is not a whole number")
        if "submitted" in record and not isinstance(
                record["submitted"], bool):
            raise BadInput("submitted is not a boolean")
        task = record.get("task")
        label = task if isinstance(task, str) \
            and T_LABEL.match(task) else f"record{index}"
        name, flags = classify(record)
        groups[name].append(label)
        for flag in flags:
            flag_counts[flag] = flag_counts.get(flag, 0) + 1
    empty_total = sum(len(groups[name]) for name in CLASSES
                      if name != "not_empty")
    return {
        "total_records": len(records),
        "empty_or_unknown_total": empty_total,
        "counts": {name: len(groups[name]) for name in CLASSES},
        "labels": groups,
        "flags": flag_counts,
        "caveats": [
            "timeout-empty means no submit was recorded; that "
            "is a proxy and can also be an overflow or a crash",
            "clean-submit-empty uses exit_code 0 as the submit "
            "proxy when no submitted field is present",
            "counts at small n are screening: signals, not "
            "evidence",
        ],
    }


def format_report(result):
    lines = [f"records: {result['total_records']}"]
    for name in CLASSES:
        labels = result["labels"][name]
        lines.append(
            f"{name}: {result['counts'][name]} "
            f"({', '.join(labels) or 'none'})")
    for flag, count in sorted(result["flags"].items()):
        lines.append(f"flag: {flag} x{count}")
    lines.extend(f"caveat: {c}" for c in result["caveats"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Split empty patches into clean-submit, "
                    "error, and no-submit (timeout) empties.")
    parser.add_argument("records", help="record file, one "
                                        "record per run")
    parser.add_argument("--json", action="store_true",
                        help="print the split as JSON")
    args = parser.parse_args(argv)
    try:
        text = Path(args.records).read_text(encoding="utf-8")
    except OSError:
        print("error: records file is unreadable", file=sys.stderr)
        return 2
    try:
        result = split(parse_records(text))
    except BadInput as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json
          else format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
