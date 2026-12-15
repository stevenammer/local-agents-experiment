#!/usr/bin/env python3
"""Check a canary-receipt.json for what's missing or odd.

Usage:
    python3 validate_receipt.py canary-receipt.json [more.json ...]
    python3 validate_receipt.py --json canary-receipt.json

The canonical shape this expects is:

    {
      "steps": 42,
      "passed": 5,
      "minutes": 31.5,
      "build_mode": "prebuilt",
      "prebuilt_tag": "canary-2026-12-14",
      "tasks": [
        {"task_id": "t1", "patch_bytes": 1234, "minutes": 4.2},
        {"task_id": "t2", "patch_bytes": 0, "minutes": 1.0}
      ]
    }

That shape is UNVERIFIED: it's guessed from the job text (steps,
passed, per-task patch_bytes, minutes, build_mode, prebuilt_tag),
not read from a real receipt, so treat the aliases below as
tolerance for a shape nobody has confirmed yet, and tighten them
once a real canary-receipt.json is in hand.

It's permissive on purpose, because receipts come from more than
one lane and a validator that rejects every variant just gets
ignored:

- Unknown keys anywhere are fine and aren't reported.
- The per-task list may sit under "tasks", "per_task", or
  "results", and "patch_bytes" may instead be a top-level object
  mapping task id to byte count.
- "steps" may be a count or a list (its length is the count).
- "minutes" may be spelled "total_minutes" or "build_minutes".
- "prebuilt_tag" may be null or absent when "build_mode" isn't
  "prebuilt"; a prebuilt build without a tag is an error, since
  nobody can tell later which image actually ran.

Findings come in two levels. Errors are things that make the
receipt unusable or self-contradictory: a missing required field,
a negative count, more passes than tasks, a patch size that isn't
a number. Warnings are odd but possible: zero minutes, a passed
task with an empty patch, a step count that doesn't match the
task list. The exit code is 1 if any file has an error, else 0;
warnings alone don't fail the run, and unreadable files count as
errors. Nothing is modified.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

TASK_LIST_KEYS = ("tasks", "per_task", "results")
MINUTES_KEYS = ("minutes", "total_minutes", "build_minutes")


def _is_number(value):
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def _is_count(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _task_rows(data):
    """The per-task rows as a list of dicts, or None if absent.

    A top-level patch_bytes mapping counts too; it's turned into
    rows so the checks below only handle one shape.
    """
    for key in TASK_LIST_KEYS:
        if isinstance(data.get(key), list):
            return data[key]
    patch_bytes = data.get("patch_bytes")
    if isinstance(patch_bytes, dict):
        return [{"task_id": task_id, "patch_bytes": size}
                for task_id, size in patch_bytes.items()]
    return None


def validate_receipt(data):
    """Findings for one receipt dict: [(level, field, message), ...]."""
    findings = []

    def error(field, message):
        findings.append(("error", field, message))

    def warn(field, message):
        findings.append(("warning", field, message))

    if not isinstance(data, dict):
        return [("error", "receipt", "top level isn't a JSON object")]

    rows = _task_rows(data)

    # steps: a count, or a list whose length is the count.
    steps = data.get("steps")
    if steps is None:
        error("steps", "missing")
    elif isinstance(steps, list):
        steps = len(steps)
    elif not _is_count(steps) or steps < 0:
        error("steps", f"must be a non-negative integer or a list: {steps!r}")
        steps = None
    if steps == 0:
        warn("steps", "zero steps, so nothing ran")
    if rows is not None and steps is not None and steps != len(rows):
        warn("steps",
             f"{steps} steps but {len(rows)} per-task rows; "
             "that's fine if steps counts agent steps, odd otherwise")

    # passed: a count that can't exceed the tasks that ran.
    passed = data.get("passed", data.get("vault_passes"))
    if passed is None:
        error("passed", "missing")
    elif not _is_count(passed) or passed < 0:
        error("passed", f"must be a non-negative integer: {passed!r}")
        passed = None
    if passed is not None and rows is not None and passed > len(rows):
        error("passed",
              f"{passed} passes but only {len(rows)} tasks listed")

    # minutes: a positive number under any of its spellings.
    minutes = next((data[k] for k in MINUTES_KEYS if k in data), None)
    if minutes is None:
        error("minutes", "missing (looked for "
              + ", ".join(MINUTES_KEYS) + ")")
    elif not _is_number(minutes) or minutes < 0:
        error("minutes", f"must be a non-negative number: {minutes!r}")
    elif minutes == 0:
        warn("minutes", "zero minutes; the clock probably didn't run")

    # build_mode and prebuilt_tag go together.
    build_mode = data.get("build_mode")
    if build_mode is None:
        error("build_mode", "missing")
    elif not isinstance(build_mode, str) or not build_mode.strip():
        error("build_mode", f"must be a non-empty string: {build_mode!r}")
        build_mode = None
    tag = data.get("prebuilt_tag")
    if build_mode == "prebuilt" and not (isinstance(tag, str)
                                         and tag.strip()):
        error("prebuilt_tag",
              "build_mode is prebuilt but there's no tag saying "
              "which image ran")
    elif tag is not None and not isinstance(tag, str):
        error("prebuilt_tag", f"must be a string or null: {tag!r}")
    elif build_mode not in (None, "prebuilt") and tag:
        warn("prebuilt_tag",
             f"tag is set but build_mode is {build_mode!r}, not prebuilt")

    # Per-task patch sizes.
    if rows is None:
        error("tasks", "no per-task rows, so patch_bytes can't be checked "
              "(looked for " + ", ".join(TASK_LIST_KEYS)
              + ", or a patch_bytes mapping)")
    else:
        if not rows:
            warn("tasks", "per-task list is empty")
        for index, row in enumerate(rows):
            where = f"tasks[{index}]"
            if not isinstance(row, dict):
                error(where, f"row isn't an object: {row!r}")
                continue
            size = row.get("patch_bytes")
            if size is None:
                error(where, "missing patch_bytes")
            elif not _is_count(size) or size < 0:
                error(where,
                      f"patch_bytes must be a non-negative integer: {size!r}")
            elif size == 0 and row.get("passed") is True:
                warn(where, "task passed with an empty patch; "
                            "possible, but worth a look")
            task_minutes = row.get("minutes")
            if task_minutes is not None and (
                    not _is_number(task_minutes) or task_minutes < 0):
                error(where,
                      f"minutes must be a non-negative number: "
                      f"{task_minutes!r}")

    return findings


def format_findings(path, findings):
    if not findings:
        return f"{path}: ok"
    lines = [f"{path}:"]
    lines += [f"  {level}: {field}: {message}"
              for level, field, message in findings]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check canary receipt files for missing or odd fields.")
    parser.add_argument("files", nargs="+", help="receipt JSON files")
    parser.add_argument("--json", action="store_true",
                        help="print findings as JSON")
    args = parser.parse_args(argv)

    report = {}
    failed = False
    for path in args.files:
        try:
            with open(path, encoding="utf-8") as handle:
                findings = validate_receipt(json.load(handle))
        except (OSError, ValueError) as error:
            findings = [("error", "file", f"can't read it: {error}")]
        report[path] = findings
        if any(level == "error" for level, _, _ in findings):
            failed = True

    if args.json:
        print(json.dumps(
            {path: [{"level": level, "field": field, "message": message}
                    for level, field, message in findings]
             for path, findings in report.items()},
            indent=2))
    else:
        for path, findings in report.items():
            print(format_findings(path, findings))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
