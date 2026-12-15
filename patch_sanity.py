#!/usr/bin/env python3
"""Sanity-check a unified-diff patch before it's scored.

Usage:
    python3 patch_sanity.py change.patch
    python3 patch_sanity.py --max-files 5 --max-hunk-lines 300 a.patch b.patch
    python3 patch_sanity.py --json change.patch

It only reads; it never modifies the patch or the tree, and it
doesn't try to apply anything. "Well-formed" here means the diff
parses as a unified diff on its own terms: file headers, then
hunks whose declared line counts match the lines that follow.
Whether it applies cleanly to a given checkout is a different
question, and this tool doesn't pretend to answer it.

Findings, each printed as one line:

- empty: the patch is empty or all whitespace.
- malformed: no diff headers at all, a hunk header that doesn't
  parse, hunk line counts that don't match the hunk body (the
  usual sign of a truncated or hand-edited patch), or a stray
  line inside a hunk.
- test-file: the patch touches a test file. That's sometimes
  legitimate, but before scoring it's exactly what you want to
  see flagged, since editing the tests can fake a pass.
- too-many-files: more than --max-files files (default 10).
- binary: a "Binary files differ" or "GIT binary patch" marker,
  or a NUL byte in the file.
- huge-hunk: a hunk with more than --max-hunk-lines body lines
  (default 500), which usually means a generated file or a
  wholesale rewrite snuck in.

The exit code is 1 if there's any finding, 0 if the patch looks
clean, and 2 if a file can't be read.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
TEST_DIRS = {"test", "tests", "testing", "__tests__", "spec", "specs"}
DEFAULT_MAX_FILES = 10
DEFAULT_MAX_HUNK_LINES = 500


def is_test_path(path):
    """True if a path looks like a test file by name or directory."""
    parts = [part for part in path.replace("\\", "/").split("/") if part]
    if not parts:
        return False
    if any(part.lower() in TEST_DIRS for part in parts[:-1]):
        return True
    name = parts[-1].lower()
    return (name.startswith("test_") or name == "conftest.py"
            or "_test." in name or ".test." in name
            or name.startswith("test.") or "_spec." in name)


def _strip_prefix(path):
    """Drop the a/ or b/ prefix git puts on diff paths."""
    path = path.strip().strip('"')
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def check_patch(text, max_files=DEFAULT_MAX_FILES,
                max_hunk_lines=DEFAULT_MAX_HUNK_LINES):
    """Findings for one patch's text: [(kind, message), ...]."""
    findings = []

    def add(kind, message):
        findings.append((kind, message))

    if "\x00" in text:
        add("binary", "patch contains NUL bytes")
    if not text.strip():
        add("empty", "patch is empty")
        return findings

    files = []          # paths touched, in order, no repeats
    hunks = 0
    lines = text.splitlines()
    index = 0
    saw_header = False

    def note_file(path):
        path = _strip_prefix(path)
        if path and path != "/dev/null" and path not in files:
            files.append(path)

    while index < len(lines):
        line = lines[index]
        index += 1
        if line.startswith("diff --git "):
            saw_header = True
            parts = line.split()
            if len(parts) >= 4:
                note_file(parts[3])
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            saw_header = True
            add("binary", f"binary change: {line}")
        elif line.startswith("--- "):
            saw_header = True
            note_file(line[4:].split("\t")[0])
        elif line.startswith("+++ "):
            saw_header = True
            note_file(line[4:].split("\t")[0])
        elif line.startswith("@@"):
            match = HUNK_RE.match(line)
            if not match:
                add("malformed", f"hunk header doesn't parse: {line!r}")
                continue
            hunks += 1
            old_left = int(match.group(2)) if match.group(2) else 1
            new_left = int(match.group(4)) if match.group(4) else 1
            body = 0
            while index < len(lines) and (old_left > 0 or new_left > 0):
                body_line = lines[index]
                if body_line.startswith("\\"):
                    index += 1  # "\ No newline at end of file"
                    continue
                if body_line.startswith("+"):
                    new_left -= 1
                elif body_line.startswith("-"):
                    old_left -= 1
                elif body_line.startswith(" ") or body_line == "":
                    old_left -= 1
                    new_left -= 1
                else:
                    break
                body += 1
                index += 1
            if old_left != 0 or new_left != 0:
                add("malformed",
                    f"hunk at line {index - body} declares counts that "
                    f"don't match its body (old left {old_left}, "
                    f"new left {new_left}); truncated or hand-edited?")
            if body > max_hunk_lines:
                add("huge-hunk",
                    f"hunk of {body} lines exceeds the "
                    f"{max_hunk_lines}-line limit")
        # Anything else (index lines, rename notes, commit text
        # before the diff) is ignored; a patch with headers and
        # hunks is what we're checking, not the wrapping.

    if not saw_header:
        add("malformed", "no diff headers found; this isn't a unified diff")
    elif hunks == 0 and not any(kind == "binary" for kind, _ in findings):
        add("malformed", "diff headers but no hunks; nothing actually changes")

    for path in files:
        if is_test_path(path):
            add("test-file", f"touches test file: {path}")
    if len(files) > max_files:
        add("too-many-files",
            f"touches {len(files)} files, over the limit of {max_files}")
    return findings


def format_findings(path, findings):
    if not findings:
        return f"{path}: ok"
    lines = [f"{path}:"]
    lines += [f"  {kind}: {message}" for kind, message in findings]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check a unified-diff patch before scoring it.")
    parser.add_argument("files", nargs="+", help="patch files to check")
    parser.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES,
                        help=f"flag patches touching more files "
                             f"(default {DEFAULT_MAX_FILES})")
    parser.add_argument("--max-hunk-lines", type=int,
                        default=DEFAULT_MAX_HUNK_LINES,
                        help=f"flag hunks with more body lines "
                             f"(default {DEFAULT_MAX_HUNK_LINES})")
    parser.add_argument("--json", action="store_true",
                        help="print findings as JSON")
    args = parser.parse_args(argv)

    report = {}
    status = 0
    for path in args.files:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            print(f"error: can't read {path}: {error}", file=sys.stderr)
            status = 2
            continue
        findings = check_patch(text, args.max_files, args.max_hunk_lines)
        report[path] = findings
        if findings and status == 0:
            status = 1

    if args.json:
        print(json.dumps(
            {path: [{"kind": kind, "message": message}
                    for kind, message in findings]
             for path, findings in report.items()},
            indent=2))
    else:
        for path, findings in report.items():
            print(format_findings(path, findings))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
