#!/usr/bin/env python3
"""Count exit_status values across many trajectory files.

Usage:
    python3 exit_status_histogram.py runs/v3 runs/v4
    python3 exit_status_histogram.py runs/v4 --json

Each argument is a directory, searched recursively for *.json
files (a plain file argument is read as one trajectory, which is
handy for a spot check). Every file is expected to be a
trajectory object with info.exit_status, for example
{"info": {"exit_status": "Submitted"}, "messages": [...]}.
That's the only field read; nothing else in the file is printed.

Files are sorted into three buckets, and the buckets are counted
separately so they can't blur together:

- counted: info.exit_status is a non-empty string.
- missing: the JSON parsed and is an object, but info is absent,
  info.exit_status is absent, or it's null or empty. The run
  didn't record a status, or this isn't a trajectory at all.
- invalid: the file can't be read, isn't valid JSON, isn't a
  JSON object, info isn't an object, or exit_status isn't a
  string. With --show-invalid the offending paths and reasons
  are listed, since a pile of invalid files usually means the
  wrong directory was passed.

The same file reached through two arguments is counted once, so
overlapping directories don't double count. A directory that
doesn't exist is an error (exit 2), not an empty result, because
a typo shouldn't look like a clean zero.

Exit codes: 0 on success (missing and invalid files are reported
in the output, not hidden in the exit code), 2 on bad arguments
or a missing input path.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def collect_files(paths):
    """Sorted, de-duplicated *.json files under the given paths."""
    found = {}
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            raise ValueError(f"no such file or directory: {raw}")
        if path.is_file():
            candidates = [path]
        else:
            candidates = sorted(path.rglob("*.json"))
        for candidate in candidates:
            found[candidate.resolve()] = candidate
    return [found[key] for key in sorted(found, key=str)]


def classify_file(path):
    """(bucket, value) for one file.

    bucket is "counted", "missing", or "invalid". value is the
    exit_status string when counted, else a short reason.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        return "invalid", f"can't read file: {error}"
    except ValueError as error:
        return "invalid", f"isn't valid JSON: {error}"
    if not isinstance(data, dict):
        return "invalid", "top level isn't a JSON object"
    info = data.get("info")
    if info is None:
        return "missing", "no info object"
    if not isinstance(info, dict):
        return "invalid", "info isn't an object"
    if "exit_status" not in info:
        return "missing", "info has no exit_status"
    status = info["exit_status"]
    if status is None or status == "":
        return "missing", "exit_status is null or empty"
    if not isinstance(status, str):
        return "invalid", \
            f"exit_status isn't a string: {status!r}"
    return "counted", status


def histogram(paths):
    """Counts over every trajectory under paths. Pure-ish: reads."""
    files = collect_files(paths)
    counts = Counter()
    missing = []
    invalid = []
    for path in files:
        bucket, value = classify_file(path)
        if bucket == "counted":
            counts[value] += 1
        elif bucket == "missing":
            missing.append({"path": str(path), "reason": value})
        else:
            invalid.append({"path": str(path), "reason": value})
    return {
        "files": len(files),
        "counts": dict(counts),
        "missing": missing,
        "invalid": invalid,
    }


def format_report(result, show_invalid=False):
    lines = [f"{result['files']} JSON file(s) examined"]
    if result["counts"]:
        for status, count in sorted(
                result["counts"].items(),
                key=lambda item: (-item[1], item[0])):
            lines.append(f"  {status}: {count}")
    else:
        lines.append("  no exit_status values counted")
    lines.append(
        f"  missing exit_status: {len(result['missing'])}")
    lines.append(f"  invalid files: {len(result['invalid'])}")
    if show_invalid:
        for entry in result["invalid"]:
            lines.append(
                f"    invalid: {entry['path']} "
                f"({entry['reason']})")
        for entry in result["missing"]:
            lines.append(
                f"    missing: {entry['path']} "
                f"({entry['reason']})")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count info.exit_status across trajectory "
                    "JSON files in one or more directories.")
    parser.add_argument("dirs", nargs="+",
                        help="directories to search recursively "
                             "for *.json trajectories")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    parser.add_argument("--show-invalid", action="store_true",
                        help="list missing and invalid file paths "
                             "with reasons")
    args = parser.parse_args(argv)
    try:
        result = histogram(args.dirs)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(result, args.show_invalid))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
