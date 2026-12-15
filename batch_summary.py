#!/usr/bin/env python3
"""Summarize many canary receipts as one markdown table.

Usage:
    python3 batch_summary.py receipt-a.json receipt-b.json
    python3 batch_summary.py receipts/          # every *.json inside

One row per receipt, in the order given (a directory's files are
taken in name order): lane, build mode, build minutes, tasks run,
vault passes, and mean minutes per task. A value the receipt
doesn't carry shows as "-", never as a made-up zero.

The receipt shape is UNVERIFIED: it's guessed from the job text
(steps, passed, per-task patch_bytes, minutes, build_mode,
prebuilt_tag), not read from a real receipt, so the aliases below
are tolerance for a shape nobody has confirmed yet.

Receipt fields read, with the aliases a receipt might use:

- lane: "lane", else "arm", "name", or "label", else the file
  name without its suffix.
- build mode: "build_mode".
- build minutes: "build_minutes", else a nested
  "build": {"minutes": ...}, else "minutes" when there's no
  separate total (see below).
- tasks run: "tasks_run", else the length of the per-task list
  ("tasks", "per_task", or "results"), else an integer "steps".
- vault passes: "vault_passes", else "passed", else a count of
  per-task rows whose "passed" or "vault_pass" is true.
- mean minutes per task: the per-task "minutes" values averaged
  when they're there, else "total_minutes" over tasks run, else
  "minutes" over tasks run.

That last fallback carries an assumption worth stating: a lone
"minutes" is treated as the batch's elapsed time, so it fills both
the build column and the mean. If a lane's "minutes" means build
time only, its mean will read low; give that lane a
"total_minutes" or per-task minutes and the table gets exact.

A file that can't be read or parsed doesn't sink the batch: it's
named on stderr, left out of the table, and the exit code is 1.
Unknown keys are ignored, same as validate_receipt.py.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

TASK_LIST_KEYS = ("tasks", "per_task", "results")
COLUMNS = ("lane", "build mode", "build minutes", "tasks run",
           "vault passes", "mean minutes per task")


def _number(value):
    if (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value)):
        return float(value)
    return None


def _count(value):
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _rows(data):
    for key in TASK_LIST_KEYS:
        if isinstance(data.get(key), list):
            return [row for row in data[key] if isinstance(row, dict)]
    return None


def summarize(data, fallback_lane):
    """One table row (a dict) from one receipt dict."""
    if not isinstance(data, dict):
        raise ValueError("top level isn't a JSON object")
    rows = _rows(data)

    lane = next((data[k] for k in ("lane", "arm", "name", "label")
                 if isinstance(data.get(k), str) and data[k].strip()),
                fallback_lane)
    build_mode = data.get("build_mode")
    if not (isinstance(build_mode, str) and build_mode.strip()):
        build_mode = None

    build = data.get("build")
    build_minutes = _number(data.get("build_minutes"))
    if build_minutes is None and isinstance(build, dict):
        build_minutes = _number(build.get("minutes"))
    total_minutes = _number(data.get("total_minutes"))
    minutes = _number(data.get("minutes"))
    if build_minutes is None and total_minutes is None:
        build_minutes = minutes

    tasks_run = _count(data.get("tasks_run"))
    if tasks_run is None and rows is not None:
        tasks_run = len(rows)
    if tasks_run is None:
        tasks_run = _count(data.get("steps"))

    vault_passes = _count(data.get("vault_passes"))
    if vault_passes is None:
        vault_passes = _count(data.get("passed"))
    if vault_passes is None and rows is not None:
        vault_passes = sum(
            1 for row in rows
            if row.get("passed") is True or row.get("vault_pass") is True)

    mean_minutes = None
    if rows:
        per_task = [_number(row.get("minutes")) for row in rows]
        if all(value is not None for value in per_task):
            mean_minutes = sum(per_task) / len(per_task)
    if mean_minutes is None and tasks_run:
        elapsed = total_minutes if total_minutes is not None else minutes
        if elapsed is not None:
            mean_minutes = elapsed / tasks_run

    return {
        "lane": lane,
        "build_mode": build_mode,
        "build_minutes": build_minutes,
        "tasks_run": tasks_run,
        "vault_passes": vault_passes,
        "mean_minutes_per_task": mean_minutes,
    }


def _cell(value, places=None):
    if value is None:
        return "-"
    if places is not None:
        return f"{value:.{places}f}"
    return str(value).replace("|", "\\|")


def format_table(rows):
    lines = ["| " + " | ".join(COLUMNS) + " |",
             "|" + "---|" * len(COLUMNS)]
    for row in rows:
        lines.append("| " + " | ".join([
            _cell(row["lane"]),
            _cell(row["build_mode"]),
            _cell(row["build_minutes"], places=1),
            _cell(row["tasks_run"]),
            _cell(row["vault_passes"]),
            _cell(row["mean_minutes_per_task"], places=2),
        ]) + " |")
    return "\n".join(lines)


def expand_paths(paths):
    """Files as given; a directory expands to its *.json, sorted."""
    expanded = []
    for path in paths:
        if os.path.isdir(path):
            expanded += [os.path.join(path, name)
                         for name in sorted(os.listdir(path))
                         if name.endswith(".json")]
        else:
            expanded.append(path)
    return expanded


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Markdown summary table over many receipts.")
    parser.add_argument("paths", nargs="+",
                        help="receipt JSON files, or directories of them")
    args = parser.parse_args(argv)

    rows = []
    failed = False
    for path in expand_paths(args.paths):
        fallback = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, encoding="utf-8") as handle:
                rows.append(summarize(json.load(handle), fallback))
        except (OSError, ValueError) as error:
            print(f"error: skipping {path}: {error}", file=sys.stderr)
            failed = True
    print(format_table(rows))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
