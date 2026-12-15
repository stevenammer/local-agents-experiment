#!/usr/bin/env python3
"""Does a planted known edit appear in the patch a lane returned?

Usage:
    python3 planted_edit_check.py BASE_DIR PLANTED RETURNED_PATCH
    python3 planted_edit_check.py base/ planted.patch lane.patch
    python3 planted_edit_check.py base/ planted_tree/ lane.patch
    python3 planted_edit_check.py --json base/ planted.patch lane.patch

BASE_DIR is the tree the lane started from. PLANTED is the known
edit, given either as a unified diff file against the base tree
or as a second tree holding the base with the edit applied.
RETURNED_PATCH is the patch file the lane returned. It may be
empty; an empty returned patch is a result, not an error, because
testing the empty-patch path end to end is the point of this tool.

The planted edit appears when every line it adds appears as an
added line for the same file in the returned patch, and every
line it removes appears as a removed line for the same file.
Line content must match exactly, including whitespace. Context
lines, hunk positions, and line numbers are ignored, so the same
edit made at a different offset still counts. Duplicate lines
count with multiplicity: planting the same line twice needs it
twice in the returned patch. The same line added to a different
file does not count.

Verdicts:

- present: every planted added and removed line is there.
- partial: some planted lines are there and some are missing.
  The missing lines are listed per file.
- absent: no planted line is there. An empty returned patch is
  always absent.
- cannot_tell: the planted edit has no added or removed text
  lines to look for, for example an empty planted patch, a
  mode-only change, or a binary file change. The check cannot
  say anything about those from patch text.

Exit codes: 0 present, 1 partial or absent, 2 bad input, 3
cannot_tell.

A planted patch is checked against the base tree before the
comparison: a file it modifies or deletes must exist in the base,
and every line it removes must occur in that base file. A planted
edit that does not fit the base tree means the test setup is
wrong, so that is an input error, not a verdict. A non-empty
returned patch with no diff headers at all is also an input
error, since it is neither a patch nor the empty patch.

Trees are walked recursively, skipping .git directories. Files
that are not UTF-8 text are reported as binary changes when they
differ between the base and planted trees.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from collections import Counter
from pathlib import Path

EXIT_CODES = {"present": 0, "partial": 1, "absent": 1,
              "cannot_tell": 3}


def _clean_path(raw):
    path = raw.strip().strip('"')
    if path == "/dev/null":
        return None
    for prefix in ("a/", "b/", "./"):
        if path.startswith(prefix):
            path = path[len(prefix):]
            break
    return path


def parse_patch(text):
    """Unified diff text to {path: {added, removed, ...}}.

    Added and removed hold line contents without the leading + or
    -, in order, duplicates kept. Git headers, plain --- and +++
    headers, new and deleted files, and renames are handled.
    Anything outside a hunk is ignored.
    """
    files = {}
    current = None
    in_hunk = False
    old_path = None

    def entry(path):
        return files.setdefault(path, {
            "added": [], "removed": [],
            "is_new": False, "is_deleted": False,
        })

    for line in text.splitlines():
        if line.startswith("diff --git "):
            current = None
            in_hunk = False
            old_path = None
            continue
        if line.startswith("--- "):
            old_path = _clean_path(line[4:].split("\t")[0])
            in_hunk = False
            continue
        if line.startswith("+++ "):
            new_path = _clean_path(line[4:].split("\t")[0])
            path = new_path if new_path is not None else old_path
            if path is None:
                raise ValueError("patch header names no file")
            current = entry(path)
            current["is_new"] = old_path is None
            current["is_deleted"] = new_path is None
            in_hunk = False
            continue
        if line.startswith("rename to "):
            current = entry(_clean_path(line[len("rename to "):]))
            in_hunk = False
            continue
        if line.startswith("@@"):
            if current is None:
                raise ValueError("patch hunk before any file header")
            in_hunk = True
            continue
        if not in_hunk or current is None:
            continue
        if line.startswith("\\"):
            continue  # "\ No newline at end of file"
        if line.startswith("+"):
            current["added"].append(line[1:])
        elif line.startswith("-"):
            current["removed"].append(line[1:])
        elif line.startswith(" ") or line == "":
            continue  # Context. Some tools strip its leading space.
        else:
            in_hunk = False
    return files


def _tree_files(root):
    root = Path(root)
    found = {}
    for path in sorted(root.rglob("*")):
        if ".git" in path.relative_to(root).parts:
            continue
        if path.is_file() and not path.is_symlink():
            found[path.relative_to(root).as_posix()] = path
    return found


def _read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def planted_from_tree(base_dir, planted_dir):
    """Planted edit as the diff from the base tree to a second tree."""
    base = _tree_files(base_dir)
    planted = _tree_files(planted_dir)
    changes = {}
    binary_changed = []
    for rel in sorted(set(base) | set(planted)):
        base_text = _read_text(base[rel]) if rel in base else ""
        planted_text = (_read_text(planted[rel])
                        if rel in planted else "")
        if base_text is None or planted_text is None:
            same = (rel in base and rel in planted
                    and base[rel].read_bytes()
                    == planted[rel].read_bytes())
            if not same:
                binary_changed.append(rel)
            continue
        if base_text == planted_text:
            continue
        diff = difflib.unified_diff(
            base_text.splitlines(), planted_text.splitlines(),
            fromfile="/dev/null" if rel not in base else f"a/{rel}",
            tofile="/dev/null" if rel not in planted else f"b/{rel}",
            lineterm="")
        changes.update(parse_patch("\n".join(diff)))
    return changes, binary_changed


def check_planted_fits_base(base_dir, planted):
    """Raise ValueError if a planted patch does not fit the base."""
    base = _tree_files(base_dir)
    for rel, change in planted.items():
        if change["is_new"]:
            continue
        if rel not in base:
            raise ValueError(
                f"planted edit touches {rel!r}, which is not in "
                f"the base tree")
        if not change["removed"]:
            continue
        base_text = _read_text(base[rel])
        if base_text is None:
            raise ValueError(
                f"planted edit removes lines from binary base "
                f"file {rel!r}")
        available = Counter(base_text.splitlines())
        for line, count in Counter(change["removed"]).items():
            if available[line] < count:
                raise ValueError(
                    f"planted edit removes a line from {rel!r} "
                    f"that the base tree does not contain: "
                    f"{line!r}")


def compare(planted, returned, binary_changed=()):
    """Verdict for a parsed planted edit against a returned patch."""
    per_file = {}
    planted_lines = 0
    found_lines = 0
    for rel, change in sorted(planted.items()):
        got = returned.get(rel, {"added": [], "removed": []})
        missing_added = list(
            (Counter(change["added"])
             - Counter(got["added"])).elements())
        missing_removed = list(
            (Counter(change["removed"])
             - Counter(got["removed"])).elements())
        total = len(change["added"]) + len(change["removed"])
        missing = len(missing_added) + len(missing_removed)
        planted_lines += total
        found_lines += total - missing
        per_file[rel] = {
            "planted_added": len(change["added"]),
            "planted_removed": len(change["removed"]),
            "missing_added": missing_added,
            "missing_removed": missing_removed,
        }
    if planted_lines == 0:
        verdict = "cannot_tell"
    elif found_lines == planted_lines:
        verdict = "present"
    elif found_lines == 0:
        verdict = "absent"
    else:
        verdict = "partial"
    return {
        "verdict": verdict,
        "planted_lines": planted_lines,
        "found_lines": found_lines,
        "binary_changed": list(binary_changed),
        "files": per_file,
    }


def check(base_dir, planted_path, returned_patch_path):
    """Full check from paths. Raises ValueError on bad input."""
    base_dir = Path(base_dir)
    planted_path = Path(planted_path)
    returned_patch_path = Path(returned_patch_path)
    if not base_dir.is_dir():
        raise ValueError(f"base tree is not a directory: {base_dir}")
    if not returned_patch_path.is_file():
        raise ValueError(
            f"returned patch is not a file: {returned_patch_path}")
    binary_changed = []
    if planted_path.is_dir():
        planted, binary_changed = planted_from_tree(
            base_dir, planted_path)
    elif planted_path.is_file():
        planted = parse_patch(
            planted_path.read_text(encoding="utf-8"))
        if planted:
            check_planted_fits_base(base_dir, planted)
    else:
        raise ValueError(
            f"planted edit is neither a patch file nor a tree: "
            f"{planted_path}")
    returned_text = returned_patch_path.read_text(encoding="utf-8")
    if returned_text.strip():
        returned = parse_patch(returned_text)
        if not returned:
            raise ValueError(
                "returned patch is not empty but has no diff "
                "file headers, so it is not a patch")
    else:
        returned = {}
    result = compare(planted, returned, binary_changed)
    result["returned_patch_empty"] = not returned_text.strip()
    return result


def format_report(result):
    lines = [f"verdict: {result['verdict']}"]
    if result.get("returned_patch_empty"):
        lines.append("returned patch is empty")
    lines.append(
        f"planted lines found: {result['found_lines']} of "
        f"{result['planted_lines']}")
    for rel, info in result["files"].items():
        lines.append(
            f"{rel}: planted +{info['planted_added']} "
            f"-{info['planted_removed']}, missing "
            f"+{len(info['missing_added'])} "
            f"-{len(info['missing_removed'])}")
        for line in info["missing_added"]:
            lines.append(f"  missing added line: {line!r}")
        for line in info["missing_removed"]:
            lines.append(f"  missing removed line: {line!r}")
    for rel in result["binary_changed"]:
        lines.append(
            f"{rel}: binary file changed in the planted edit; "
            f"patch text cannot confirm it")
    if result["verdict"] == "cannot_tell":
        lines.append(
            "the planted edit has no added or removed text "
            "lines to look for")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Say whether a planted known edit appears "
                    "in the patch a lane returned.")
    parser.add_argument("base_dir", help="base tree directory")
    parser.add_argument("planted",
                        help="planted edit: a patch file against "
                             "the base tree, or a tree with the "
                             "edit applied")
    parser.add_argument("returned_patch",
                        help="patch file the lane returned; may "
                             "be empty")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    args = parser.parse_args(argv)
    try:
        result = check(args.base_dir, args.planted,
                       args.returned_patch)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))
    return EXIT_CODES[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
