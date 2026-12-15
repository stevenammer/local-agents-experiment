#!/usr/bin/env python3
"""Build a README-style index of the Python files in a directory.

Usage:
    python3 tool_index.py [directory] [--out TOOL_INDEX.md]

Scope: every *.py file sitting directly in one directory
(default: the current directory), no recursion. Each row shows
the file name, the first line of its module docstring, whether a
test file sits beside it, and how many tests that file holds.

Test counts are static. The test file is parsed with ast and its
test methods are counted (any function whose name starts with
test_, at module level or inside a class); nothing gets imported
or run. So the count says how many tests exist, not whether they
pass, and a test generated at runtime wouldn't be counted. Test
files get their own rows too, since the index covers every .py
file; for those rows the test file column says "itself" and the
count is its own.

A file with no docstring says so instead of getting an invented
description, and a file that can't be parsed gets a row saying
that, since hiding it would make the index lie by omission.

Exit codes: 0 = index written, 2 = the directory can't be read
or the output can't be written.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path


def _parse(path):
    """(first docstring line, test count) or (None, None)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError):
        return None, None
    doc = ast.get_docstring(tree)
    first = doc.strip().splitlines()[0].strip() if doc and \
        doc.strip() else "(no docstring)"
    count = sum(
        1 for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_"))
    return first, count


def collect(directory):
    """Rows: (file, description, test file, test count)."""
    root = Path(directory)
    rows = []
    for path in sorted(root.glob("*.py")):
        first, own_count = _parse(path)
        if first is None:
            rows.append((path.name, "(couldn't be parsed)", "-", "-"))
            continue
        if path.name.startswith("test_"):
            rows.append((path.name, first, "itself", str(own_count)))
            continue
        test_path = root / f"test_{path.name}"
        if test_path.is_file():
            _, count = _parse(test_path)
            rows.append((path.name, first, "yes",
                         str(count) if count is not None else "?"))
        else:
            rows.append((path.name, first, "no", "-"))
    return rows


def format_table(rows):
    lines = ["| file | description | test file | tests |",
             "|---|---|---|---|"]
    for name, first, has_test, count in rows:
        first = " ".join(first.split()).replace("|", "\\|")
        lines.append(f"| {name} | {first} | {has_test} | {count} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="README-style index of every .py file in one "
                    "directory (default: current directory, no "
                    "recursion). Test counts are static; nothing "
                    "gets run.")
    parser.add_argument("directory", nargs="?", default=".",
                        help="directory holding the tools")
    parser.add_argument("--out", help="write the index here "
                                      "instead of stdout")
    args = parser.parse_args(argv)
    if not Path(args.directory).is_dir():
        print(f"error: {args.directory} isn't a directory",
              file=sys.stderr)
        return 2
    table = format_table(collect(args.directory))
    try:
        if args.out:
            Path(args.out).write_text(table, encoding="utf-8")
        else:
            sys.stdout.write(table)
    except OSError as error:
        print(f"error: can't write output: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
