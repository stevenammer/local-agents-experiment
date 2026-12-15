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
reports that rather than calling it a clean no-op.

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
import subprocess
import sys
from pathlib import Path


def _git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args],
        capture_output=True, text=True, timeout=60)


def _strip_prefix(path):
    path = path.strip().strip('"')
    if path in ("/dev/null", ""):
        return None
    for prefix in ("a/", "b/"):
        if path.startswith(prefix):
            return path[2:]
    return path


def files_from_headers(patch_text):
    """Touched files from patch headers, in first-seen order."""
    files = []
    for line in patch_text.splitlines():
        path = None
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                path = _strip_prefix(parts[3])
        elif line.startswith("+++ ") or line.startswith("--- "):
            path = _strip_prefix(line[4:].split("\t")[0])
        elif line.startswith(("rename to ", "copy to ",
                              "rename from ", "copy from ")):
            path = _strip_prefix(line.split(" ", 2)[2])
        if path and path not in files:
            files.append(path)
    return files


def files_from_numstat(directory, patch_path):
    """Touched files from git apply --numstat, or None."""
    result = _git(directory, "apply", "--numstat",
                  str(patch_path))
    if result.returncode != 0:
        return None
    files = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2] and parts[2] not in files:
            files.append(parts[2])
    return files


def is_allowed(path, allowed):
    for entry in allowed:
        entry = entry.strip()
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
    if files is None:
        files = files_from_headers(patch_text)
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


def format_report(report):
    lines = [
        "applies: " + ("yes" if report["applies"] else "no"),
        f"files touched: {len(report['files'])}",
    ]
    lines += [f"  {name}" for name in report["files"]]
    if not report["allowed_checked"]:
        lines.append("allowed list: none given, outside check "
                     "wasn't run")
    elif report["outside_allowed"]:
        lines.append("outside allowed list: "
                     + ", ".join(report["outside_allowed"]))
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
