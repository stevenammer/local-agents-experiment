#!/usr/bin/env python3
"""Report which files and hunks two patches both touch.

Usage:
    python3 patch_overlap.py run_a.patch run_b.patch
    python3 patch_overlap.py run_a.patch run_b.patch --json

It's for comparing two runs on the same task: did they edit
the same files, and did their hunks land on the same lines?

Which line ranges decide overlap, and why: the verdict uses
OLD-side ranges (the @@ -start,len side). Two runs on the
same task start from the same base tree, so old-side
coordinates are comparable across patches. New-side
coordinates aren't: each patch's own earlier hunks shift its
later line numbers, so two new-side ranges can look apart
when they edit the same base lines, or look together when
they don't. New-side ranges are still printed for each
overlapping pair, labeled as information only, because a
reader checking one patch by hand thinks in new-side lines.
If the two patches don't share a base tree, the old-side
verdict doesn't mean much and this tool can't tell; that's
on the caller.

Range rules: a hunk with len > 0 covers start..start+len-1.
A hunk with len 0 is an insertion point after line `start`
(start 0 means before line 1, the new-file shape); it
overlaps a range when the point sits inside it or on its
edge line, and two insertion points overlap when they're
the same point. Adjacent ranges that only touch at a
boundary line do overlap on that shared line; ranges that
end the line before the other starts don't.

An empty patch (no bytes, or whitespace only) is reported
as empty, loudly, and overlaps nothing; it isn't an error,
because empty patches are a real run outcome worth naming.
A non-empty file with no parseable hunks is bad input
(exit 2): claiming "no overlap" for a patch we couldn't
read would be a lie. A file entry with no hunks (binary
change, mode-only change, rename with no content change)
can still overlap at file level; that's reported as
file-level only, with no hunk pairs invented for it.

File identity uses the new-side path (+++ / diff --git b/
side), falling back to the old-side path for deletions.
Renames therefore match on the destination name only; a
rename in one patch and an edit of the old name in the
other won't be flagged. That's a known gap, UNTESTED
against real rename patches.

Claims: parsing is checked by the tests against invented
patch shapes (OPENED: the fixtures in the test file). No
real run patch was OPENED, so odd shapes (quoted paths with
spaces, combined diffs, /dev/null on both sides) are
UNTESTED and may parse wrong; the tool says so rather than
guessing when it can't find hunks at all.

Exit codes: 0 = no overlapping hunks and no shared files
Exit codes: 1 = overlap found (shared file, with or without hunk pairs)
Exit codes: 2 = bad input (missing file, non-empty patch with no hunks)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HUNK_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _strip_prefix(path):
    path = path.strip().strip('"')
    if path in ("/dev/null", ""):
        return None
    for prefix in ("a/", "b/"):
        if path.startswith(prefix):
            return path[2:]
    return path


def parse_patch(text):
    """Parse unified-diff text into {path: [hunk, ...]}.

    A hunk is a dict with old_start, old_len, new_start,
    new_len, and index (1-based within its file). Files
    with no hunks map to an empty list. Order is first-seen.
    """
    files = {}
    current = None        # path hunks currently attach to
    pending_old = None    # --- path waiting for its +++
    for line in text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            current = _strip_prefix(parts[3]) if len(parts) >= 4 \
                else None
            pending_old = _strip_prefix(parts[2]) \
                if len(parts) >= 4 else None
            if current is not None:
                files.setdefault(current, [])
            continue
        if line.startswith("--- "):
            pending_old = _strip_prefix(line[4:].split("\t")[0])
            continue
        if line.startswith("+++ "):
            new = _strip_prefix(line[4:].split("\t")[0])
            current = new if new is not None else pending_old
            if current is not None:
                files.setdefault(current, [])
            continue
        if line.startswith(("rename to ", "copy to ")):
            current = _strip_prefix(line.split(" ", 2)[2])
            if current is not None:
                files.setdefault(current, [])
            continue
        match = HUNK_RE.match(line)
        if match:
            if current is None:
                current = pending_old
            if current is None:
                continue
            hunks = files.setdefault(current, [])
            hunks.append({
                "index": len(hunks) + 1,
                "old_start": int(match.group(1)),
                "old_len": int(match.group(2))
                    if match.group(2) is not None else 1,
                "new_start": int(match.group(3)),
                "new_len": int(match.group(4))
                    if match.group(4) is not None else 1,
            })
    return files


def _span(start, length):
    """(lo, hi, is_point) for one side of a hunk."""
    if length == 0:
        return (start, start, True)
    return (start, start + length - 1, False)


def ranges_overlap(a_start, a_len, b_start, b_len):
    a_lo, a_hi, _ = _span(a_start, a_len)
    b_lo, b_hi, _ = _span(b_start, b_len)
    return a_lo <= b_hi and b_lo <= a_hi


def _fmt_range(start, length):
    if length == 0:
        return f"insert after {start}"
    if length == 1:
        return f"{start}"
    return f"{start}-{start + length - 1}"


def compare(text_a, text_b):
    """Overlap report dict for two patch texts."""
    files_a = parse_patch(text_a)
    files_b = parse_patch(text_b)
    shared = [name for name in files_a if name in files_b]
    pairs = []
    for name in shared:
        for ha in files_a[name]:
            for hb in files_b[name]:
                if ranges_overlap(ha["old_start"], ha["old_len"],
                                  hb["old_start"], hb["old_len"]):
                    pairs.append({
                        "file": name,
                        "a_hunk": ha["index"],
                        "b_hunk": hb["index"],
                        "a_old": _fmt_range(ha["old_start"],
                                            ha["old_len"]),
                        "b_old": _fmt_range(hb["old_start"],
                                            hb["old_len"]),
                        "a_new": _fmt_range(ha["new_start"],
                                            ha["new_len"]),
                        "b_new": _fmt_range(hb["new_start"],
                                            hb["new_len"]),
                        "new_side_overlaps": ranges_overlap(
                            ha["new_start"], ha["new_len"],
                            hb["new_start"], hb["new_len"]),
                    })
    return {
        "a_empty": not text_a.strip(),
        "b_empty": not text_b.strip(),
        "a_files": list(files_a),
        "b_files": list(files_b),
        "a_hunks": sum(len(v) for v in files_a.values()),
        "b_hunks": sum(len(v) for v in files_b.values()),
        "shared_files": shared,
        "only_a": [n for n in files_a if n not in files_b],
        "only_b": [n for n in files_b if n not in files_a],
        "overlapping_hunks": pairs,
        "file_level_only": [
            n for n in shared
            if not any(p["file"] == n for p in pairs)],
    }


def format_report(report):
    lines = []
    for label in ("a", "b"):
        if report[f"{label}_empty"]:
            lines.append(f"patch {label.upper()}: EMPTY "
                         "(no files, no hunks)")
        else:
            lines.append(
                f"patch {label.upper()}: "
                f"{len(report[f'{label}_files'])} file(s), "
                f"{report[f'{label}_hunks']} hunk(s)")
    lines.append("shared files: "
                 + (", ".join(report["shared_files"]) or "none"))
    if report["only_a"]:
        lines.append("only in A: " + ", ".join(report["only_a"]))
    if report["only_b"]:
        lines.append("only in B: " + ", ".join(report["only_b"]))
    pairs = report["overlapping_hunks"]
    lines.append(f"overlapping hunks (old-side ranges): "
                 f"{len(pairs)}")
    for pair in pairs:
        lines.append(
            f"  {pair['file']}: A hunk {pair['a_hunk']} "
            f"old {pair['a_old']} (new {pair['a_new']}) x "
            f"B hunk {pair['b_hunk']} old {pair['b_old']} "
            f"(new {pair['b_new']})")
    for name in report["file_level_only"]:
        lines.append(f"  {name}: shared file, no overlapping "
                     "hunks (file-level only)")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report which files and hunks two "
                    "patches both touch, by old-side line "
                    "ranges.")
    parser.add_argument("patch_a", help="first patch file")
    parser.add_argument("patch_b", help="second patch file")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)

    texts = {}
    for label, name in (("a", args.patch_a), ("b", args.patch_b)):
        path = Path(name)
        if not path.is_file():
            print(f"error: {name} isn't a file", file=sys.stderr)
            return 2
        try:
            texts[label] = path.read_text(
                encoding="utf-8", errors="surrogateescape")
        except OSError as error:
            print(f"error: can't read {name}: {error}",
                  file=sys.stderr)
            return 2
    report = compare(texts["a"], texts["b"])
    for label, name in (("a", args.patch_a), ("b", args.patch_b)):
        if not report[f"{label}_empty"] \
                and report[f"{label}_hunks"] == 0 \
                and not report[f"{label}_files"]:
            print(f"error: {name} isn't empty but no diff "
                  "headers or hunks parsed; won't claim "
                  "no overlap", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sys.stdout.write(format_report(report))
    if report["shared_files"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
