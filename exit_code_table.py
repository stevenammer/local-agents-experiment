#!/usr/bin/env python3
"""Collect documented exit codes from tool docstrings into a table.

Usage:
    python3 exit_code_table.py [directory] [--out TABLE.md]

Scope, stated plainly: it reads the *.py files sitting directly
in one directory (default: the current directory), skips test
files (test_*.py), doesn't recurse, and only reads each module's
docstring. Codes documented anywhere else, in comments or argparse
help or the code itself, don't show up here.

Conventions it understands, because the tools in this repo don't
all write it the same way:
- a paragraph: "Exit codes: 0 on success, 2 on bad input." The
  singular "Exit code:" works too, and so do "0 = ...", "0 when
  ...", "0 if ...", and bare "0 clean, 1 partial" spellings. The
  paragraph runs to the next blank line.
- one "Exit codes: N = ..." line per code, repeated.
- a table after an "Exit codes ...:" line, one indented
  "code   meaning" row per line, with wrapped meanings on more
  deeply indented lines.

Tools that only mention codes in docstring prose ("the exit code
is 1 if ...") aren't parsed, since pulling a meaning out of a
sentence like that would be guessing. They get a row saying so.
Tools with no mention at all get an "undocumented" row. Nothing
here invents a meaning for a code it couldn't read.

The paragraph parser is a heuristic: it splits on commas,
semicolons, and periods that sit right before a number, keeps
codes up to 20 in rising order, and ignores numbers followed by
unit words like "steps". A meaning containing ", 5 steps" could
still fool it, so spot-check rows that look odd.

Exit codes: 0 = table written, 2 = the directory can't be read
or the output can't be written.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

SECTION = re.compile(r"[Ee]xit codes?\s*:")
TABLE_ROW = re.compile(r"^(\s+)(\d{1,3})\s{2,}(\S.*)$")
SEGMENT = re.compile(r"[,;.]\s*(?=\d{1,3}\b)")
CODE_START = re.compile(r"^(\d{1,3})\b\s*(?:=\s*)?(.*)$", re.S)
UNIT_WORDS = {"steps", "minutes", "seconds", "chars", "tasks",
              "files", "lines", "bytes", "tests", "runs"}
PROSE_MENTION = re.compile(
    r"[Ee]xit codes?\b|\bexits? \d+\b|\bexit status\b")


def _table_codes(lines, start):
    """Rows from an indented code table, or None if there isn't one."""
    rows = []
    index = start
    while index < len(lines) and not lines[index].strip():
        index += 1
    base_indent = None
    while index < len(lines):
        line = lines[index]
        match = TABLE_ROW.match(line)
        if match and (base_indent is None
                      or len(match.group(1)) == base_indent):
            base_indent = len(match.group(1))
            rows.append([int(match.group(2)), match.group(3).strip()])
        elif rows and line.strip() and base_indent is not None \
                and len(line) - len(line.lstrip()) > base_indent:
            rows[-1][1] += " " + line.strip()  # wrapped meaning
        else:
            break
        index += 1
    return [(code, meaning) for code, meaning in rows] or None


def _paragraph_codes(text):
    """(code, meaning) pairs from an "Exit codes: ..." paragraph."""
    paragraph = text.split("\n\n", 1)[0].replace("\n", " ")
    # Repeated "Exit codes: N = ..." lines: the label itself is
    # the segment boundary.
    paragraph = re.sub(r"\bExit codes?\s*:\s*(?=\d)", "; ",
                       paragraph)
    codes = []
    for segment in SEGMENT.split(paragraph):
        match = CODE_START.match(segment.strip())
        if not match:
            continue
        code = int(match.group(1))
        meaning = match.group(2).strip().rstrip(".").strip()
        first_word = meaning.split(" ", 1)[0].lower() if meaning else ""
        if code > 20 or first_word in UNIT_WORDS:
            continue
        if codes and code <= codes[-1][0]:
            continue  # codes rise; a stray number doesn't
        if meaning:
            codes.append((code, meaning))
    return codes


def parse_docstring(doc):
    """(status, [(code, meaning), ...]) for one module docstring.

    status is "documented", "prose only", or "undocumented".
    """
    if not doc:
        return "undocumented", []
    match = SECTION.search(doc)
    if match:
        rest = doc[match.end():]
        first_line, _, after = rest.partition("\n")
        if not first_line.strip():
            rows = _table_codes(after.splitlines(), 0)
            if rows:
                return "documented", rows
        codes = _paragraph_codes(rest)
        if codes:
            return "documented", codes
    # An intro line like "Exit codes, so a shell script can gate
    # on the class:" followed by a table, with no colon right
    # after the words "Exit codes".
    intro = re.search(r"[Ee]xit codes?\b", doc)
    if intro:
        lines = doc[intro.end():].splitlines()
        for offset in range(min(9, len(lines))):
            rows = _table_codes(lines, offset)
            if rows:
                return "documented", rows
    if PROSE_MENTION.search(doc):
        return "prose only", []
    return "undocumented", []


def collect(directory):
    """Rows for every tool in a directory: (tool, code, meaning)."""
    rows = []
    for path in sorted(Path(directory).glob("*.py")):
        if path.name.startswith("test_"):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            doc = ast.get_docstring(tree)
        except (OSError, SyntaxError, ValueError):
            rows.append((path.name, "-",
                         "couldn't be parsed, so its docstring "
                         "wasn't read"))
            continue
        status, codes = parse_docstring(doc)
        if status == "documented":
            for code, meaning in codes:
                rows.append((path.name, str(code), meaning))
        elif status == "prose only":
            rows.append((path.name, "-",
                         "codes mentioned in docstring prose only; "
                         "not parsed, read the docstring rather "
                         "than guessing"))
        else:
            rows.append((path.name, "-",
                         "undocumented in the docstring"))
    return rows


def format_table(rows):
    lines = ["| tool | code | meaning |", "|---|---|---|"]
    for tool, code, meaning in rows:
        meaning = meaning.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {tool} | {code} | {meaning} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Table of exit codes documented in tool "
                    "docstrings in one directory (default: "
                    "current directory, test files skipped, no "
                    "recursion).")
    parser.add_argument("directory", nargs="?", default=".",
                        help="directory holding the tools")
    parser.add_argument("--out", help="write the table here "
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
