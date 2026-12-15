#!/usr/bin/env python3
"""One-line summary of a unified diff.

Usage:
    python3 patch_stats.py change.patch
    python3 patch_stats.py change.patch --allowed src/a.py tests/
    git diff | python3 patch_stats.py -

Prints exactly one line: how many files were touched, lines
added and removed, whether tests were touched, and, when an
allowed list is given, whether every touched file is inside it.
The same numbers are available to code through patch_stats().

Definitions, so the line can be checked by hand:

- A file is touched when it appears as the old or new path of a
  file diff, /dev/null excluded. A rename touches both paths.
  The a/ and b/ prefixes git adds are stripped. A path with a
  trailing tab and timestamp, as plain diff -u writes, keeps
  only the path part.
- Added and removed lines are counted inside hunks only (after
  an @@ line, until the next file diff), so the +++ and ---
  header lines can't be miscounted, and a removed line whose
  text starts with dashes still counts once.
- Tests were touched when any touched path contains "test",
  case-insensitively. That's the whole rule; it will also match
  a path like latest.py, and that's stated here rather than
  hidden, because a smarter rule would need to know the repo.
- An allowed entry matches a touched path exactly, or, when it
  ends with /, as a directory prefix. Paths are compared after
  stripping a leading ./ from both sides. With no allowed list,
  the line says allowed=not-given instead of guessing.

This module is standalone: allowed_files_gate.py parses diffs
the same way but doesn't import this file, so either can be
copied out on its own.

Exit codes: 0 on success (an empty patch is a valid, boring
result), 2 when the patch can't be read.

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


def parse_diff(text):
    """(touched paths in order, added, removed) from diff text."""
    touched = []
    added = 0
    removed = 0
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
            continue
        if in_hunk:
            if line.startswith("+"):
                added += 1
            elif line.startswith("-"):
                removed += 1
    return touched, added, removed


def _is_allowed(path, allowed):
    for entry in allowed:
        cleaned = entry[2:] if entry.startswith("./") else entry
        if cleaned.endswith("/"):
            if path.startswith(cleaned):
                return True
        elif path == cleaned:
            return True
    return False


def patch_stats(text, allowed=None):
    """Summary dict for diff text. allowed=None means not given."""
    touched, added, removed = parse_diff(text)
    outside = None
    if allowed is not None:
        outside = [p for p in touched if not _is_allowed(p, allowed)]
    return {
        "files_touched": touched,
        "file_count": len(touched),
        "lines_added": added,
        "lines_removed": removed,
        "tests_touched": any("test" in p.lower() for p in touched),
        "allowed": allowed,
        "outside_allowed": outside,
        "inside_allowed": None if outside is None
        else not outside,
    }


def format_line(stats):
    if stats["inside_allowed"] is None:
        allowed_word = "not-given"
    elif stats["inside_allowed"]:
        allowed_word = "yes"
    else:
        allowed_word = "no"
    paths = ",".join(stats["files_touched"]) or "none"
    return (
        f"files={stats['file_count']} "
        f"added={stats['lines_added']} "
        f"removed={stats['lines_removed']} "
        f"tests_touched={'yes' if stats['tests_touched'] else 'no'} "
        f"inside_allowed={allowed_word} paths={paths}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print a one-line summary of a unified diff.")
    parser.add_argument("patch",
                        help="patch file, or - for stdin")
    parser.add_argument("--allowed", nargs="+", action="append",
                        metavar="PATH",
                        help="allowed files, or directories "
                             "ending in /; repeatable")
    args = parser.parse_args(argv)
    try:
        if args.patch == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.patch).read_text(
                encoding="utf-8", errors="replace")
    except OSError as error:
        print(f"error: can't read patch: {error}",
              file=sys.stderr)
        return 2
    allowed = None if not args.allowed else [
        entry for group in args.allowed for entry in group]
    print(format_line(patch_stats(text, allowed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
