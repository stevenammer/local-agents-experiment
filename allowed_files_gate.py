#!/usr/bin/env python3
"""Fail when a patch edits files outside an allowed list.

Usage:
    python3 allowed_files_gate.py change.patch \\
        --allowed src/a.py src/b.py
    python3 allowed_files_gate.py change.patch \\
        --allowed src/ --allowed tests/test_a.py
    git diff | python3 allowed_files_gate.py - --allowed src/

This enforces the "edit only these files" rule after the run:
exit 0 when every touched file is allowed, exit 1 when at least
one isn't, with the offending paths named so the failure can be
acted on without rerunning anything by hand. Exit 2 means the
gate itself couldn't run (unreadable patch, or no allowed list
given), which is kept distinct from a real violation so a
script doesn't mistake a typo for a bad patch. An empty patch
touches nothing, so it passes, and the message says that's why.

An allowed entry matches a touched path exactly, or, when it
ends with /, as a directory prefix. Paths are compared after
stripping git's a/ and b/ prefixes and any leading ./, so
--allowed ./src/a.py and a patch touching src/a.py agree. A
rename touches both its old and new paths, so both must be
allowed. /dev/null isn't a file and is never counted.

Diff parsing follows the same approach as patch_stats.py
(touched paths from --- and +++ header lines outside hunks),
but this module is standalone on purpose and doesn't import it:
a gate that gets copied into a run directory shouldn't break
because its neighbour wasn't copied too.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _clean_path(raw):
    """Path from a --- or +++ line, or None for /dev/null."""
    path = raw.strip().split("\t")[0].strip()
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        path = path[1:-1]
    if path == "/dev/null" or not path:
        return None
    if path.startswith(("a/", "b/")):
        path = path[2:]
    if path.startswith("./"):
        path = path[2:]
    return path


def touched_files(text):
    """Paths a unified diff touches, in order, de-duplicated."""
    touched = []
    in_hunk = False
    for line in text.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
            continue
        if line.startswith("@@"):
            in_hunk = True
            continue
        if not in_hunk and line.startswith(("--- ", "+++ ")):
            path = _clean_path(line[4:])
            if path is not None and path not in touched:
                touched.append(path)
    return touched


def _is_allowed(path, allowed):
    for entry in allowed:
        cleaned = entry[2:] if entry.startswith("./") else entry
        if cleaned.endswith("/"):
            if path.startswith(cleaned):
                return True
        elif path == cleaned:
            return True
    return False


def check_patch(text, allowed):
    """(touched, outside) for diff text against the allowed list."""
    if not allowed:
        raise ValueError(
            "no allowed files given; the gate can't pass or "
            "fail a patch against an empty rule")
    touched = touched_files(text)
    outside = [p for p in touched if not _is_allowed(p, allowed)]
    return touched, outside


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Exit 1 if a patch edits files outside "
                    "the allowed list.")
    parser.add_argument("patch",
                        help="patch file, or - for stdin")
    parser.add_argument("--allowed", nargs="+", action="append",
                        metavar="PATH", required=True,
                        help="allowed files, or directories "
                             "ending in /; repeatable")
    args = parser.parse_args(argv)
    allowed = [entry for group in args.allowed for entry in group]
    try:
        if args.patch == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.patch).read_text(
                encoding="utf-8", errors="replace")
        touched, outside = check_patch(text, allowed)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if outside:
        print(
            "FAIL: patch edits file(s) outside the allowed "
            "list: " + ", ".join(outside))
        print("allowed: " + ", ".join(allowed))
        return 1
    if not touched:
        print("PASS: patch touches no files, so nothing is "
              "outside the allowed list")
    else:
        print(
            f"PASS: all {len(touched)} touched file(s) are "
            f"inside the allowed list: " + ", ".join(touched))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
