#!/usr/bin/env python3
"""Check whether a patch would apply, and what files it touches.

Usage:
    python3 patch_apply_check.py change.patch repo_dir/
    python3 patch_apply_check.py change.patch repo_dir/ \\
        --allow src/foo.py --allow tests/
    python3 patch_apply_check.py change.patch repo_dir/ \\
        --allow-file allowed.txt --json

It runs `git apply --check` inside the directory and reports
whether that passes, which files the patch touches, and, when
an allowed list is given, whether any touched file is outside
it. It doesn't apply anything and doesn't modify the directory
or the patch. Touched files come from `git apply --numstat`
when git can parse the patch, and from the patch headers
(diff --git, ---, +++, rename/copy from/to) when it can't, so
a patch that doesn't apply still names its files. Paths are
reported the way git reports them, with the a/ and b/ prefixes
already stripped, which is the -p1 default.

An allowed entry matches a touched file when it's the exact
path, a directory prefix (with or without the trailing slash),
or a glob pattern that matches the whole path (fnmatch, so
"src/*.py" doesn't match "src/sub/x.py" only if the pattern
says so; fnmatch's * does cross slashes, so write patterns
with that in mind). With no allowed list, the outside check
isn't run and the report says so instead of claiming a pass.

An empty patch doesn't apply: git rejects it, and this tool
reports that rather than calling it a clean no-op. A whitespace
only patch is the same. Renames name both the old and the new
path, so an allowed list is checked against both ends. Header
parsing tracks hunk line counts, so a removed line that looks
like a header ("--- a/fake.py" inside a hunk) doesn't invent a
touched file, and paths with spaces or git's quoted form parse
whole instead of splitting into fragments. An allowed list
with no usable entries is bad input (exit 2), not a list that
quietly puts every file outside. A leading "./" on an allowed
entry is ignored.

Exit codes: 0 = patch applies and no touched file is outside the allowed list (or no list was given)
Exit codes: 1 = patch doesn't apply, or a touched file is outside the allowed list
Exit codes: 2 = bad input (missing patch or directory, unreadable patch, git not found)

Claims: the git behavior here was checked by running the tests
against a temp git repo (OPENED: local git, via the test run).
No real batch patch was OPENED, so patch shapes beyond plain
git diffs are UNTESTED.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path


def _git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args],
        capture_output=True, text=True, timeout=60)


def _unquote(path):
    """Undo git's C-style quoting of unusual paths, if present."""
    path = path.strip()
    if len(path) < 2 or not (path.startswith('"')
                             and path.endswith('"')):
        return path
    body = path[1:-1]
    raw = bytearray()
    index = 0
    escapes = {"n": 10, "t": 9, '"': 34, "\\": 92}
    while index < len(body):
        char = body[index]
        if char == "\\" and index + 1 < len(body):
            nxt = body[index + 1]
            if nxt in escapes:
                raw.append(escapes[nxt])
                index += 2
                continue
            octal = body[index + 1:index + 4]
            if len(octal) == 3 and all(
                    c in "01234567" for c in octal):
                raw.append(int(octal, 8))
                index += 4
                continue
        raw.extend(char.encode("utf-8", "surrogateescape"))
        index += 1
    return raw.decode("utf-8", "surrogateescape")


def _strip_prefix(path):
    path = _unquote(path)
    if path in ("/dev/null", ""):
        return None
    for prefix in ("a/", "b/"):
        if path.startswith(prefix):
            return path[2:]
    return path


def _diff_git_paths(line):
    """(old, new) paths from a diff --git line, either may be None.

    Paths can contain spaces, so splitting on whitespace invents
    fragments ("sp ace.py" became "ace.py"). Quoted paths are
    matched as quoted strings; plain paths split at the last
    " b/" boundary, which is right unless a path itself contains
    " b/", where the ---/+++ lines still carry the true names.
    """
    rest = line[len("diff --git "):].strip()
    quoted = re.findall(r'"(?:[^"\\]|\\.)*"', rest)
    if len(quoted) >= 2:
        return _strip_prefix(quoted[0]), _strip_prefix(quoted[1])
    match = re.match(r"(a/.*) (b/.*)$", rest)
    if match:
        return _strip_prefix(match.group(1)), \
            _strip_prefix(match.group(2))
    parts = rest.split()
    if len(parts) >= 2:
        return _strip_prefix(parts[0]), _strip_prefix(parts[1])
    return None, None


def files_from_headers(patch_text):
    """Touched files from patch headers, in first-seen order.

    Hunk bodies are skipped by line count: a removed line whose
    text starts with "-- " arrives as "--- ..." and used to be
    read as a file header, inventing a touched file.
    """
    files = []

    def add(path):
        if path and path not in files:
            files.append(path)

    hunk_old = hunk_new = 0
    for line in patch_text.splitlines():
        if hunk_old > 0 or hunk_new > 0:
            if line.startswith("\\"):
                continue
            if line.startswith("+"):
                hunk_new -= 1
            elif line.startswith("-"):
                hunk_old -= 1
            else:
                hunk_old -= 1
                hunk_new -= 1
            continue
        if line.startswith("diff --git "):
            old, new = _diff_git_paths(line)
            add(old)
            add(new)
        elif line.startswith("@@ "):
            match = re.match(
                r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@",
                line)
            if match:
                hunk_old = int(match.group(2) or 1)
                hunk_new = int(match.group(4) or 1)
        elif line.startswith("+++ ") or line.startswith("--- "):
            add(_strip_prefix(line[4:].split("\t")[0]))
        elif line.startswith(("rename to ", "copy to ",
                              "rename from ", "copy from ")):
            add(_strip_prefix(line.split(" ", 2)[2]))
    return files


def _numstat_paths(field):
    """Paths from one numstat field, expanding rename arrows."""
    if " => " not in field:
        return [field]
    before, after = field.split(" => ", 1)
    # Forms: "old => new" and "dir/{old => new}/file".
    brace = re.match(r"^(.*)\{(.*)$", before)
    close = re.match(r"^(.*)\}(.*)$", after)
    if brace and close:
        prefix, old_part = brace.groups()
        new_part, suffix = close.groups()
        return [prefix + old_part + suffix,
                prefix + new_part + suffix]
    return [before, after]


def files_from_numstat(directory, patch_path):
    """Touched files from git apply --numstat, or None."""
    result = _git(directory, "apply", "--numstat",
                  str(patch_path))
    if result.returncode != 0:
        return None
    files = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2]:
            for path in _numstat_paths(parts[2]):
                if path not in files:
                    files.append(path)
    return files


def is_allowed(path, allowed):
    for entry in allowed:
        entry = entry.strip()
        while entry.startswith("./"):
            entry = entry[2:]
        if not entry:
            continue
        if path == entry or path == entry.rstrip("/"):
            return True
        prefix = entry if entry.endswith("/") else entry + "/"
        if path.startswith(prefix):
            return True
        if any(ch in entry for ch in "*?[") \
                and fnmatch.fnmatch(path, entry):
            return True
    return False


def check(patch_path, directory, allowed=None):
    """Report dict for one patch and directory. Pure-ish: the
    only side effect is running git in check/numstat mode,
    which doesn't write to the tree."""
    patch_path = Path(patch_path).resolve()
    directory = Path(directory).resolve()
    patch_text = patch_path.read_text(
        encoding="utf-8", errors="surrogateescape")
    result = _git(directory, "apply", "--check", str(patch_path))
    applies = result.returncode == 0
    detail = (result.stderr or result.stdout).strip()
    files = files_from_numstat(directory, patch_path)
    header_files = files_from_headers(patch_text)
    if files is None:
        files = header_files
    else:
        # Numstat names only the new side of a pure rename.
        # Union in the header names so both ends get checked
        # against the allowed list.
        for path in header_files:
            if path not in files:
                files.append(path)
    outside = None
    if allowed is not None:
        outside = [f for f in files if not is_allowed(f, allowed)]
    return {
        "applies": applies,
        "files": files,
        "allowed_checked": allowed is not None,
        "outside_allowed": outside,
        "detail": detail[:500],
    }


def _clean_name(name):
    return "".join(
        char if char.isprintable() else f"\\x{ord(char):02x}"
        for char in name)


def format_report(report):
    lines = [
        "applies: " + ("yes" if report["applies"] else "no"),
        f"files touched: {len(report['files'])}",
    ]
    lines += [f"  {_clean_name(name)}" for name in report["files"]]
    if not report["allowed_checked"]:
        lines.append("allowed list: none given, outside check "
                     "wasn't run")
    elif report["outside_allowed"]:
        lines.append("outside allowed list: "
                     + ", ".join(_clean_name(name) for name
                                 in report["outside_allowed"]))
    else:
        lines.append("outside allowed list: none")
    if not report["applies"] and report["detail"]:
        lines.append("git said: "
                     + report["detail"].splitlines()[0][:200])
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report whether a patch would apply with "
                    "git apply --check, which files it touches, "
                    "and whether any are outside an allowed list.")
    parser.add_argument("patch", help="patch file")
    parser.add_argument("directory",
                        help="directory to check the patch against")
    parser.add_argument("--allow", action="append", default=None,
                        metavar="PATH",
                        help="allowed path, directory prefix, or "
                             "glob; repeatable")
    parser.add_argument("--allow-file", default=None,
                        help="file with one allowed entry per "
                             "line; blank lines and # comments "
                             "are skipped")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)

    if not Path(args.patch).is_file():
        print(f"error: {args.patch} isn't a file", file=sys.stderr)
        return 2
    if not Path(args.directory).is_dir():
        print(f"error: {args.directory} isn't a directory",
              file=sys.stderr)
        return 2
    allowed = list(args.allow) if args.allow else None
    if args.allow_file:
        try:
            entries = [
                line.strip() for line in
                Path(args.allow_file).read_text(
                    encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")]
        except OSError as error:
            print(f"error: can't read {args.allow_file}: {error}",
                  file=sys.stderr)
            return 2
        allowed = (allowed or []) + entries
    if allowed is not None and not any(
            entry.strip() for entry in allowed):
        print("error: the allowed list has no usable entries, "
              "so every file would read as outside it; pass at "
              "least one path or drop the list", file=sys.stderr)
        return 2
    try:
        report = check(args.patch, args.directory, allowed)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sys.stdout.write(format_report(report))
    if not report["applies"] or report["outside_allowed"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
