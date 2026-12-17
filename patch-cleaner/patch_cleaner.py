#!/usr/bin/env python3
"""Remove junk file sections from a unified diff.

Usage: patch_cleaner.py [DIFF_FILE] --edit-files FILE [FILE ...]
DIFF_FILE defaults to stdin ("-" also means stdin). The cleaned diff
goes to stdout so stdout stays a clean, applyable diff. The warning
line and the one-line summary "kept N files, removed M (names)" go
to stderr. A section is removed only when its file is not on the
edit list AND matches junk: lockfiles (package-lock.json, yarn.lock,
pnpm-lock.yaml, poetry.lock), backup names (*.backup, *.bak, *.orig,
*~), or new files under node_modules/ or __pycache__/ or *.pyc.
Non-edit-list non-junk files are kept and named in the warning.
Exit 0 on success, 2 if the diff cannot be parsed or read.
Standard library only, no network.
"""

import argparse, re, shlex, sys

LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock"}
BACKUP_SUFFIXES = (".backup", ".bak", ".orig", "~")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
BINARY_RE = re.compile(r"^Binary files (.+) and (.+) differ\s*$")

class ParseError(ValueError):
    """The input is not a unified diff this tool can trust."""

def normalize(path):
    if path is None or path == "/dev/null":
        return path
    while path.startswith("./"):
        path = path[2:]
    if path[:2] in ("a/", "b/"):
        path = path[2:]
    return path

def edit_set(edit_files):
    """Edit paths plus a/ b/ stripped variants, so either form matches."""
    names = set()
    for name in edit_files:
        cleaned = name[2:] if name.startswith("./") else name
        names.add(cleaned)
        names.add(normalize(cleaned))
    return names

def is_junk(path, is_new):
    parts = path.split("/")
    base = parts[-1]
    if base in LOCKFILES or base.endswith(BACKUP_SUFFIXES):
        return True
    if is_new and ("node_modules" in parts or "__pycache__" in parts):
        return True
    return bool(is_new and base.endswith(".pyc"))

def unquote(token):
    token = token.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        try:
            return shlex.split(token)[0]
        except (ValueError, IndexError):
            return token[1:-1]
    return token

def header_path(line):
    rest = line[4:].rstrip("\n").rstrip("\r")
    if "\t" in rest:
        rest = rest.split("\t", 1)[0]
    return unquote(rest.strip())

def git_header_paths(line):
    try:
        tokens = shlex.split(line.rstrip("\n"))
    except ValueError as exc:
        raise ParseError(f"bad diff header: {line.strip()!r}") from exc
    if len(tokens) != 4 or tokens[:2] != ["diff", "--git"]:
        raise ParseError(f"bad diff header: {line.strip()!r}")
    return tokens[2], tokens[3]

def section_start(lines, i):
    if lines[i].startswith("diff --git "):
        return True
    return (lines[i].startswith("--- ")
            and i + 1 < len(lines) and lines[i + 1].startswith("+++ "))

def parse(text):
    """Split into (preamble_lines, sections); each section is a dict
    with raw lines, old/new paths and is_new. Hunk bodies are consumed
    by @@ line counts, so hunk content that looks like a file header
    cannot split a section. Preamble (e.g. format-patch headers) is
    preserved verbatim."""
    lines = text.splitlines(keepends=True)
    preamble, sections = [], []
    i = 0
    while i < len(lines) and not section_start(lines, i):
        preamble.append(lines[i])
        i += 1
    if not sections and i >= len(lines):
        if text.strip():
            raise ParseError("no file sections found; not a unified diff")
        return preamble, sections
    while i < len(lines):
        section, i = parse_section(lines, i)
        sections.append(section)
    return preamble, sections

def parse_section(lines, i):
    section = {"lines": [], "old": None, "new": None, "is_new": False}
    git_old = git_new = rename_old = rename_new = None
    minus = plus = binary_old = binary_new = None
    old_left = new_left = 0
    started = i
    while i < len(lines):
        line = lines[i]
        if old_left or new_left:
            old_left, new_left = consume_hunk_line(line, old_left, new_left)
            section["lines"].append(line)
            i += 1
            continue
        if i > started and section_start(lines, i):
            # A ---/+++ pair is this section's own header when it
            # matches the diff --git paths; otherwise it starts the
            # next (plain) section.
            own_header = (line.startswith("--- ") and minus is None
                          and git_old is not None
                          and header_path(line) in ("/dev/null", git_old)
                          and header_path(lines[i + 1]) in ("/dev/null", git_new))
            if not own_header:
                break
        if line.startswith("diff --git "):
            git_old, git_new = git_header_paths(line)
        elif line.startswith("new file mode"):
            section["is_new"] = True
        elif line.startswith(("rename from ", "copy from ")):
            rename_old = unquote(line.split(" from ", 1)[1].strip())
        elif line.startswith(("rename to ", "copy to ")):
            rename_new = unquote(line.split(" to ", 1)[1].strip())
        elif line.startswith("--- "):
            if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
                raise ParseError(f"--- line without +++ line: {line.strip()!r}")
            minus = header_path(line)
        elif line.startswith("+++ "):
            plus = header_path(line)
        elif line.startswith("@@"):
            match = HUNK_RE.match(line)
            if not match:
                raise ParseError(f"bad hunk header: {line.strip()!r}")
            old_left = int(match.group(2)) if match.group(2) else \
                (0 if match.group(1) == "0" else 1)
            new_left = int(match.group(4)) if match.group(4) else \
                (0 if match.group(3) == "0" else 1)
        elif line.startswith("Binary files "):
            match = BINARY_RE.match(line.rstrip("\n"))
            if not match:
                raise ParseError(f"bad binary line: {line.strip()!r}")
            binary_old, binary_new = unquote(match.group(1)), unquote(match.group(2))
        # Anything else (index, mode, similarity, GIT binary patch
        # body, "\ No newline at end of file", trailing signature)
        # is carried verbatim as part of this section.
        section["lines"].append(line)
        i += 1
    if old_left or new_left:
        raise ParseError("diff ends inside a hunk (truncated)")
    section["old"] = minus or rename_old or binary_old or git_old
    section["new"] = plus or rename_new or binary_new or git_new
    if section["old"] is None and section["new"] is None:
        raise ParseError("file section with no identifiable path")
    if section["old"] == "/dev/null":
        section["is_new"] = True
    return section, i

def consume_hunk_line(line, old_left, new_left):
    if line.startswith("\\"):
        return old_left, new_left
    marker = line[:1]
    if marker == "+":
        new_left -= 1
    elif marker == "-":
        old_left -= 1
    elif marker in (" ", "\n", "\r", ""):
        old_left -= 1
        new_left -= 1
    else:
        raise ParseError(f"unexpected line inside hunk: {line.strip()!r}")
    if old_left < 0 or new_left < 0:
        raise ParseError("hunk has more lines than its @@ header claims")
    return old_left, new_left

def clean(text, edit_files):
    preamble, sections = parse(text)
    allowed = edit_set(edit_files)
    out, kept, removed, warned = list(preamble), [], [], []
    for section in sections:
        old, new = normalize(section["old"]), normalize(section["new"])
        candidates = [p for p in (old, new) if p and p != "/dev/null"]
        effective = new if new and new != "/dev/null" else old
        if any(p in allowed for p in candidates):
            keep = True
        elif is_junk(effective, section["is_new"]):
            keep = False
        else:
            keep = True
            warned.append(effective)
        if keep:
            out.extend(section["lines"])
            kept.append(effective)
        else:
            removed.append(effective)
    return "".join(out), kept, removed, warned

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Remove junk file sections from a unified diff.")
    parser.add_argument("diff_file", nargs="?", default="-",
                        help="diff file to read (default: stdin)")
    parser.add_argument("--edit-files", action="append", nargs="+",
                        default=[], metavar="FILE",
                        help="files the patch is allowed to edit; "
                             "may be repeated")
    args = parser.parse_args(argv)
    edit_files = [name for group in args.edit_files for name in group]
    try:
        if args.diff_file == "-":
            raw = sys.stdin.buffer.read()
        else:
            with open(args.diff_file, "rb") as handle:
                raw = handle.read()
    except OSError as exc:
        print(f"error: cannot read input: {exc}", file=sys.stderr)
        return 2
    text = raw.decode("utf-8", errors="surrogateescape")
    try:
        output, kept, removed, warned = clean(text, edit_files)
    except ParseError as exc:
        print(f"error: cannot parse diff: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output.encode("utf-8", errors="surrogateescape"))
    if warned:
        print("warning: kept files not on edit list: " + ", ".join(warned),
              file=sys.stderr)
    print(f"kept {len(kept)} files, removed {len(removed)} "
          f"({', '.join(removed)})", file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
