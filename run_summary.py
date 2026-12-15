#!/usr/bin/env python3
"""Summarize one batch output directory as a single table.

Usage:
    python3 run_summary.py batch_dir/
    python3 run_summary.py --json batch_dir/

One row per task: task, exit_status, patch bytes, steps, class,
and minutes. The class comes from empty_patch_guard.py v2 (this
file imports it, so the two can't drift apart), which means
OVERFLOW_WITH_PATCH, FORMAT_ERROR_END, and MISSING show up here
exactly as the guard defines them. No task text is ever printed:
message contents and task description fields aren't read for
output, and a task identifier is only taken from an id-shaped
field or a file name, never from prose.

JSON output schema (this is the contract a later comparison tool
consumes, so it shouldn't change shape casually):

    [
      {
        "task": "task-1",            string, the task identifier
        "exit_status": "Submitted",  string, or null when no
                                     trajectory or receipt names one
        "patch_bytes": 1234,         integer, or null when no
                                     patch file, submission, or
                                     receipt byte count exists
        "steps": 12,                 integer, or null when unknown
        "class": "HAS_PATCH",        string, an empty_patch_guard
                                     v2 class
        "minutes": 4.2,              number, or null when unknown
        "pass": true                 true or false when the
                                     receipt records a per-task
                                     pass or fail, else null
      }
    ]

Rows are sorted by task. Every key is always present. Unknown
values are null, never a made-up zero. Minutes from a seconds
field are divided by 60 and rounded to 3 decimal places;
minutes read directly are passed through as numbers.

Assumed directory shape, stated plainly because a real batch
directory is NOT OPENED here and every shape below is therefore
UNVERIFIED against one. The reader is defensive instead of
strict, and it doesn't crash on missing fields:

- The directory is walked recursively. Trajectory JSONs, patch
  files (*.patch and *.diff), and receipt JSONs can sit at the
  top level or in per-task subdirectories.
- A trajectory is a JSON object with a "messages" list (the
  guard also accepts "trajectory" or "history") and usually an
  "info" object carrying "exit_status" and maybe "instance_id",
  "steps", and a minutes or seconds field. A bare list of
  messages also counts. This follows the queue 7 modeled
  fixture shape, UNTESTED against a real capture, plus the
  exit_status values doc33 reports from real runs.
- A receipt is a JSON file whose name contains "receipt", or
  any non-trajectory JSON object with a per-task list under
  "tasks", "per_task", or "results", or a top-level list of
  per-task objects. Per-task rows may carry "task_id" (also
  "instance_id", "id", or an id-shaped "task" or "name"),
  "minutes", "patch_bytes", "steps", a pass or fail marker
  ("passed", "pass", "vault_pass", or a "result", "pass_fail",
  or "status" string of pass, passed, fail, or failed), and
  optional "trajectory" or "patch" file paths relative to the
  receipt or the batch directory. That receipt shape is the
  UNVERIFIED one validate_receipt.py and batch_summary.py
  already assumed, extended with the pass and path fields; it
  isn't a confirmed interface.
- Task identity is merged across sources. A trajectory takes
  its task from info.instance_id or a top-level id field when
  present, else from its file name with suffixes like ".traj"
  or "_trajectory" stripped. A patch file takes its task from
  its file name the same way. A file with a generic name like
  "trajectory.json" or "patch.diff" inside a subdirectory
  takes the subdirectory's name as its task. Receipt rows name
  their task directly. So a task known only from a receipt row
  or a patch file, with no trajectory anywhere, is reported
  with class MISSING instead of being dropped, which is the
  missing-trajectory shape doc33 reports.
- Steps come from an info step count when there is one
  ("steps", "n_steps", "step_count", "num_steps"), else from
  counting assistant messages, else from the receipt row.
  Counting assistant messages is an assumption about what a
  step is, UNVERIFIED; it's labeled here rather than hidden.
- Patch bytes come from the patch file's actual size, else
  from info.submission, else from the receipt row's
  patch_bytes. When only a receipt byte count exists, a count
  above zero is treated as a non-empty patch for classifying,
  since the patch text itself isn't available to check for
  whitespace. That's an assumption, and it can be wrong for a
  whitespace-only patch.
- Minutes come from the receipt row first, then from the
  trajectory info. A lone top-level receipt "minutes" is a
  batch total, so it isn't copied onto every task.
- Pass or fail comes only from the receipt. Without a receipt
  row saying so, "pass" is null, even when a patch exists.

Failure handling: a missing or non-directory argument exits 2.
A malformed JSON file, an unreadable file, or a duplicate
trajectory or patch for one task doesn't sink the summary; the
problem is named on stderr, the affected row degrades to class
ERROR (or keeps its first file, for duplicates), the table
still prints, and the exit code is 1. A trajectory that exists
but has no patch source at all (no patch file, no submission,
no receipt byte count) is class ERROR with patch_bytes null,
because calling it empty would be a guess. An empty directory
prints just the header, or [] with --json, and exits 0.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import empty_patch_guard as guard

COLUMNS = ("task", "exit_status", "patch_bytes", "steps",
           "class", "minutes")
TASK_LIST_KEYS = ("tasks", "per_task", "results")
ID_KEYS = ("task_id", "instance_id", "id")
# "task" and "name" might hold prose, so they're only trusted
# when the value looks like an identifier, not a sentence.
MAYBE_ID_KEYS = ("task", "name")
ID_SHAPE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,79}$")
GENERIC_STEMS = {
    "trajectory", "traj", "patch", "diff", "run", "output",
    "result", "results", "submission", "model_patch",
    "model-patch",
}
STEM_SUFFIXES = (".traj", "_trajectory", "-trajectory",
                 ".trajectory", "_traj", "-traj", "_patch",
                 "-patch", ".patch")
STEP_KEYS = ("steps", "n_steps", "step_count", "num_steps")
MINUTE_KEYS = ("minutes", "elapsed_minutes", "duration_minutes",
               "wall_minutes")
SECOND_KEYS = ("seconds", "elapsed_seconds", "duration_seconds",
               "wall_seconds", "elapsed_s")
PASS_STRINGS = {"pass", "passed", "true", "yes"}
FAIL_STRINGS = {"fail", "failed", "false", "no"}


def _number(value):
    if (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0):
        return float(value)
    return None


def _count(value):
    if isinstance(value, int) and not isinstance(value, bool) \
            and value >= 0:
        return value
    if isinstance(value, list):
        return len(value)
    return None


def _id_from(mapping):
    """An id-shaped task identifier from a dict, or None."""
    if not isinstance(mapping, dict):
        return None
    for key in ID_KEYS:
        value = mapping.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    for key in MAYBE_ID_KEYS:
        value = mapping.get(key)
        if isinstance(value, str) and ID_SHAPE.match(value.strip()):
            return value.strip()
    return None


def _task_from_path(path, root):
    """Task identifier implied by a file's name and place."""
    stem = path.name
    for suffix in (".json", ".patch", ".diff"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    lowered = stem.lower()
    for suffix in STEM_SUFFIXES:
        if lowered.endswith(suffix) and len(stem) > len(suffix):
            stem = stem[: -len(suffix)]
            lowered = stem.lower()
            break
    if lowered in GENERIC_STEMS:
        parent = path.parent
        if parent != root and parent.name:
            return parent.name
    return stem


def _pass_from(row):
    """True, False, or None from a receipt row's pass markers."""
    for key in ("passed", "pass", "vault_pass"):
        value = row.get(key)
        if isinstance(value, bool):
            return value
    for key in ("result", "pass_fail", "status"):
        value = row.get(key)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in PASS_STRINGS:
                return True
            if lowered in FAIL_STRINGS:
                return False
    return None


def _minutes_from(mapping):
    """Minutes from a dict's minute or second fields, or None."""
    if not isinstance(mapping, dict):
        return None
    for key in MINUTE_KEYS:
        value = _number(mapping.get(key))
        if value is not None:
            return value
    for key in SECOND_KEYS:
        value = _number(mapping.get(key))
        if value is not None:
            return round(value / 60.0, 3)
    return None


def _steps_from_info(info, messages):
    for key in STEP_KEYS:
        value = _count(info.get(key))
        if value is not None:
            return value
    if messages is not None:
        return sum(1 for m in messages
                   if isinstance(m, dict)
                   and m.get("role") == "assistant")
    return None


def _is_trajectory(data):
    if isinstance(data, list):
        return bool(data) and all(isinstance(m, dict) for m in data)
    if not isinstance(data, dict):
        return False
    if any(isinstance(data.get(key), list)
           for key in ("messages", "trajectory", "history")):
        return True
    info = data.get("info")
    return isinstance(info, dict) and "exit_status" in info


def _receipt_rows(data):
    """Per-task receipt rows, or None when data isn't a receipt."""
    if isinstance(data, list):
        rows = [row for row in data if isinstance(row, dict)]
        if rows and any(_id_from(row) is not None
                        or "patch_bytes" in row for row in rows):
            return rows
        return None
    if not isinstance(data, dict):
        return None
    for key in TASK_LIST_KEYS:
        if isinstance(data.get(key), list):
            return [row for row in data[key]
                    if isinstance(row, dict)]
    patch_bytes = data.get("patch_bytes")
    if isinstance(patch_bytes, dict):
        return [{"task_id": task, "patch_bytes": size}
                for task, size in patch_bytes.items()]
    if _id_from(data) is not None and (
            "patch_bytes" in data or "minutes" in data
            or _pass_from(data) is not None):
        return [data]
    return None


class _Task:
    """Everything found for one task, before classifying."""

    def __init__(self, task):
        self.task = task
        self.trajectory = None      # parsed JSON, when present
        self.trajectory_seen = False
        self.trajectory_bad = False
        self.patch_bad = False
        self.patch_text = None      # str, when a patch file exists
        self.patch_file_bytes = None
        self.receipt = None         # receipt row dict, when present


def summarize(root):
    """Rows for a batch directory: (rows, warnings).

    rows follow the JSON schema in the module docstring.
    warnings is a list of strings for stderr; a non-empty list
    means something was malformed, unreadable, or duplicated.
    """
    root = Path(root)
    warnings = []
    tasks = {}

    def task_for(name):
        if name not in tasks:
            tasks[name] = _Task(name)
        return tasks[name]

    files = sorted(p for p in root.rglob("*") if p.is_file())
    json_data = {}
    for path in files:
        if path.suffix.lower() != ".json":
            continue
        try:
            json_data[path] = json.loads(
                path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            warnings.append(f"can't read {path}: {error}")
            json_data[path] = None

    # Receipts first, so their rows and any explicit trajectory
    # or patch paths can claim files before name-based matching.
    path_hints = {}
    for path in files:
        data = json_data.get(path)
        if data is None or _is_trajectory(data):
            continue
        rows = _receipt_rows(data)
        if rows is None:
            if "receipt" in path.name.lower():
                warnings.append(
                    f"{path}: named like a receipt but no "
                    "per-task rows found in it")
            continue
        for row in rows:
            name = _id_from(row)
            if name is None:
                warnings.append(
                    f"{path}: receipt row without a task id, "
                    "skipped")
                continue
            entry = task_for(name)
            if entry.receipt is None:
                entry.receipt = row
            for key in ("trajectory", "trajectory_file", "traj",
                        "patch", "patch_file"):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    for base in (path.parent, root):
                        candidate = (base / value).resolve()
                        path_hints[candidate] = name

    for path in files:
        suffix = path.suffix.lower()
        if suffix in (".patch", ".diff"):
            name = path_hints.get(path.resolve()) \
                or _task_from_path(path, root)
            entry = task_for(name)
            if entry.patch_text is not None:
                warnings.append(
                    f"{path}: second patch file for task "
                    f"{name}, keeping the first")
                continue
            try:
                raw = path.read_bytes()
            except OSError as error:
                warnings.append(f"can't read {path}: {error}")
                entry.patch_bad = True
                entry.patch_text = ""
                entry.patch_file_bytes = None
                continue
            entry.patch_text = raw.decode("utf-8", "surrogateescape")
            entry.patch_file_bytes = len(raw)
        elif suffix == ".json":
            data = json_data.get(path)
            hinted = path_hints.get(path.resolve())
            if data is not None and not _is_trajectory(data) \
                    and hinted is None:
                continue  # a receipt, or an unrelated JSON file
            if data is None and "receipt" in path.name.lower() \
                    and hinted is None:
                continue  # already warned about above
            name = hinted
            if name is None and isinstance(data, dict):
                name = _id_from(data.get("info")) or _id_from(data)
            if name is None:
                name = _task_from_path(path, root)
            entry = task_for(name)
            if entry.trajectory_seen:
                warnings.append(
                    f"{path}: second trajectory for task "
                    f"{name}, keeping the first")
                continue
            entry.trajectory_seen = True
            if data is None or not _is_trajectory(data):
                entry.trajectory_bad = True
                if data is not None:
                    warnings.append(
                        f"{path}: doesn't look like a trajectory")
            else:
                entry.trajectory = data

    rows = [_row_for(tasks[name]) for name in sorted(tasks)]
    return rows, warnings


def _row_for(entry):
    """One schema row from everything found for a task."""
    receipt = entry.receipt or {}
    info = guard.info_of(entry.trajectory) \
        if entry.trajectory is not None else {}
    messages = None
    if entry.trajectory is not None:
        try:
            messages = guard.messages_of(entry.trajectory)
        except ValueError:
            messages = None

    # Patch source, best first: the file, then info.submission,
    # then a receipt byte count standing in for the text.
    patch_text = entry.patch_text
    patch_bytes = entry.patch_file_bytes
    if patch_text is None and isinstance(info.get("submission"), str):
        patch_text = info["submission"]
        patch_bytes = len(patch_text.encode("utf-8", "surrogatepass"))
    if patch_text is None:
        receipt_bytes = _count(receipt.get("patch_bytes"))
        if receipt_bytes is not None:
            patch_bytes = receipt_bytes
            patch_text = "x" if receipt_bytes > 0 else ""

    exit_status = info.get("exit_status")
    if not (isinstance(exit_status, str) and exit_status.strip()):
        exit_status = receipt.get("exit_status")
    if not (isinstance(exit_status, str) and exit_status.strip()):
        exit_status = None

    if entry.trajectory_bad or entry.patch_bad:
        name = "ERROR"
    elif not entry.trajectory_seen:
        # Known from a receipt or a patch file, but no trajectory
        # file exists. That's the guard's MISSING class.
        name = guard.classify(None, patch_text or "")["class"]
    elif patch_text is None:
        name = "ERROR"
    else:
        try:
            name = guard.classify(entry.trajectory, patch_text)["class"]
        except ValueError:
            name = "ERROR"

    steps = _steps_from_info(info, messages)
    if steps is None:
        steps = _count(receipt.get("steps"))
    minutes = _minutes_from(receipt)
    if minutes is None:
        minutes = _minutes_from(info)

    return {
        "task": entry.task,
        "exit_status": exit_status,
        "patch_bytes": patch_bytes,
        "steps": steps,
        "class": name,
        "minutes": minutes,
        "pass": _pass_from(receipt),
    }


def _cell(value, places=None):
    if value is None:
        return "-"
    if places is not None:
        return f"{value:.{places}f}"
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_table(rows):
    lines = ["| " + " | ".join(COLUMNS) + " |",
             "|" + "---|" * len(COLUMNS)]
    for row in rows:
        lines.append("| " + " | ".join([
            _cell(row["task"]),
            _cell(row["exit_status"]),
            _cell(row["patch_bytes"]),
            _cell(row["steps"]),
            _cell(row["class"]),
            _cell(row["minutes"], places=1),
        ]) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Summarize a batch output directory (receipt "
                    "JSON, trajectory JSONs, patch files) as one "
                    "table of task, exit_status, patch bytes, "
                    "steps, class, and minutes. Classes come "
                    "from empty_patch_guard v2. No task text is "
                    "printed.")
    parser.add_argument("directory", help="batch output directory")
    parser.add_argument("--json", action="store_true",
                        help="print the JSON schema documented in "
                             "the module docstring instead of "
                             "the table")
    args = parser.parse_args(argv)

    root = Path(args.directory)
    if not root.is_dir():
        print(f"error: {args.directory} isn't a directory",
              file=sys.stderr)
        return 2
    rows, warnings = summarize(root)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(format_table(rows))
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
