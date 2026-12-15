#!/usr/bin/env python3
"""Show where two canary scripts differ and gate the diff.

Usage:
    python3 canary_diff_check.py OLD NEW
        [--begin MARKER] [--end MARKER]
        [--allow-pattern REGEX ...]

It prints one line per differing range, with 1-based line
ranges in both files, as in "old 3-4 -> new 3-5 (replace)".
An insertion or deletion shows the empty side as
"(none after N)", where N is the line it follows, and 0
means it sits before the first line. It then prints one
verdict line: "ALLOWED: all differences inside allowed
regions", or "NOT ALLOWED: N differing lines outside".
Identical files print "no differences" and count as allowed.

A differing line is allowed in either of two ways, and the
two can be mixed:
  - It sits inside a marker region in the new file. A region
    runs from a line that contains the begin marker through
    the next line that contains the end marker, and both
    marker lines count as inside, so adding the whole block
    doesn't flag its own markers. The defaults are
    "# BEGIN F4" and "# END F4"; --begin and --end change
    them. Several regions are fine. If there aren't any
    markers, there isn't any region, and that isn't an
    error by itself. A begin marker that hasn't got a
    matching end marker, an end marker without a begin, or
    a nested begin marker is bad input.
  - It matches one of the --allow-pattern regexes, which
    can be repeated. Patterns are searched, not anchored,
    against the line text without its newline.

Old lines have no place in the new file, so they can't sit
inside a region directly. A deleted old line counts as
inside when its deletion point falls between a begin and
an end marker in the new file. Replaced old lines count as
inside only when every new line that replaces them sits
inside a region. Otherwise an old line needs a pattern.

Honest limits: the ranges come from difflib SequenceMatcher
opcodes, and line-diff alignment can misattribute moved
lines, so a moved block can show up as a delete plus an
insert somewhere it didn't really change. The real canary
scripts are NOT OPENED, so this is UNTESTED against them;
it can't prove on its own that a diff is only the intended
code, it can only show where the lines differ.

Exit codes: 0 = allowed (including identical),
1 = not allowed, 2 = bad input (a file that can't be read,
a regex that doesn't compile, or unmatched markers).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path


def find_regions(lines, begin, end):
    """Marker regions as (start, end) 1-based inclusive pairs.

    Raises ValueError if the markers don't pair up cleanly.
    A line counts as a marker line when it contains the
    marker text; the begin marker is checked first.
    """
    regions = []
    open_start = None
    for number, line in enumerate(lines, start=1):
        if begin in line:
            if open_start is not None:
                raise ValueError(
                    "nested begin marker at new line "
                    f"{number}")
            open_start = number
        elif end in line:
            if open_start is None:
                raise ValueError(
                    "end marker without a begin marker at "
                    f"new line {number}")
            regions.append((open_start, number))
            open_start = None
    if open_start is not None:
        raise ValueError(
            "begin marker without an end marker at new line "
            f"{open_start}")
    return regions


def _format_range(start, stop):
    """1-based range for the 0-based half-open [start, stop)."""
    if start == stop:
        return f"(none after {start})"
    if stop - start == 1:
        return str(start + 1)
    return f"{start + 1}-{stop}"


def _new_line_inside(number, regions):
    return any(start <= number <= stop
               for start, stop in regions)


def _deletion_inside(point, regions):
    """True if a deletion after `point` new lines is inside.

    The point has to fall after the begin marker line and
    before the end marker line, so deleting just outside a
    region doesn't sneak in.
    """
    return any(start <= point < stop
               for start, stop in regions)


def compare(old_lines, new_lines, regions, patterns):
    """Return (range lines, count of lines outside).

    `patterns` holds compiled regexes. Every differing old
    and new line is counted once if it isn't allowed.
    """
    def pattern_ok(line):
        return any(p.search(line) for p in patterns)

    range_lines = []
    outside = 0
    matcher = difflib.SequenceMatcher(
        a=old_lines, b=new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        range_lines.append(
            f"old {_format_range(i1, i2)} -> "
            f"new {_format_range(j1, j2)} ({tag})")
        for number in range(j1 + 1, j2 + 1):
            if not _new_line_inside(number, regions) \
                    and not pattern_ok(new_lines[number - 1]):
                outside += 1
        if tag == "delete":
            region_ok = _deletion_inside(j1, regions)
        elif tag == "replace":
            region_ok = j2 > j1 and all(
                _new_line_inside(n, regions)
                for n in range(j1 + 1, j2 + 1))
        else:
            region_ok = True
        for index in range(i1, i2):
            if not region_ok and not pattern_ok(old_lines[index]):
                outside += 1
    return range_lines, outside


def _load_lines(path):
    """File lines without newlines, or None if unreadable."""
    try:
        return Path(path).read_text(
            encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print differing line ranges and whether "
                    "they all sit inside allowed regions.")
    parser.add_argument("old", help="old canary script")
    parser.add_argument("new", help="new canary script")
    parser.add_argument("--begin", default="# BEGIN F4",
                        help="begin marker text "
                             "(default: %(default)s)")
    parser.add_argument("--end", default="# END F4",
                        help="end marker text "
                             "(default: %(default)s)")
    parser.add_argument("--allow-pattern", action="append",
                        default=[], metavar="REGEX",
                        help="regex for allowed differing "
                             "lines; can be repeated")
    args = parser.parse_args(argv)

    old_lines = _load_lines(args.old)
    new_lines = _load_lines(args.new)
    if old_lines is None or new_lines is None:
        which = "old" if old_lines is None else "new"
        print(f"ERROR: {which} file is unreadable")
        return 2
    patterns = []
    for text in args.allow_pattern:
        try:
            patterns.append(re.compile(text))
        except re.error:
            print("ERROR: an --allow-pattern regex "
                  "doesn't compile")
            return 2
    try:
        regions = find_regions(new_lines, args.begin, args.end)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2

    range_lines, outside = compare(
        old_lines, new_lines, regions, patterns)
    if range_lines:
        for line in range_lines:
            print(line)
    else:
        print("no differences")
    if outside:
        print(f"NOT ALLOWED: {outside} differing lines outside")
        return 1
    print("ALLOWED: all differences inside allowed regions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
