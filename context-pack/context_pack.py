"""Build a small markdown context pack for a repo plus a spec file.

The pack doesn't try to summarize anything. It just gathers, in code,
the folder tree, the files a spec says to edit, and where each failing
test name lives, so a reader doesn't have to go hunting for them.
"""

import argparse
import os
import sys

SKIP_DIRS = {".git", "node_modules", "dist"}
TEST_DIRS = {"test", "tests", "__tests__"}
EDIT_PREFIX = "Edit only these files:"
TESTS_HEADER = "Tests that fail now and must pass:"
CONTEXT_LINES = 15
DEFAULT_MAX_CHARS = 12000


def parse_spec(text):
    """Return (edit_files, test_names) pulled out of a spec's text.

    We don't guess at other shapes: the edit list is the last line that
    starts with the edit prefix, and the test names are the "- name"
    bullets after the tests header. Either part can be missing, and
    that's fine, we just return an empty list for it.
    """
    edit_files = []
    test_names = []
    in_tests = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(EDIT_PREFIX):
            # The spec ends this line with a period that isn't part of
            # the last file name, so we drop exactly one trailing dot.
            rest = line[len(EDIT_PREFIX):].strip()
            # Real specs keep going on the same line ("a.js. Do not edit
            # tests ..."), so the list ends at the first sentence break.
            cut = rest.find(". ")
            if cut != -1:
                rest = rest[:cut]
            if rest.endswith("."):
                rest = rest[:-1]
            edit_files = [
                part.strip().strip("`'\"")
                for part in rest.split(",")
                if part.strip()
            ]
            in_tests = False
            continue
        if line == TESTS_HEADER:
            in_tests = True
            continue
        if in_tests:
            if line.startswith("- "):
                name = line[2:].strip().strip("`")
                if name:
                    test_names.append(name)
            elif line:
                # A non-bullet line means the list is over. We don't
                # keep scanning, or later bullets would sneak in.
                in_tests = False
    return edit_files, test_names


def build_tree(repo):
    """Return the repo tree to depth 2 as a list of text lines.

    Junk folders aren't shown at all, and we don't descend past depth
    2, because the point is orientation, not a full inventory.
    """
    lines = [os.path.basename(os.path.abspath(repo)) + "/"]

    def entries(path):
        try:
            names = os.listdir(path)
        except OSError:
            return []
        kept = [n for n in names if n not in SKIP_DIRS]
        # Folders first, then files, each sorted, so the output doesn't
        # shuffle between runs.
        return sorted(
            kept,
            key=lambda n: (not os.path.isdir(os.path.join(path, n)), n),
        )

    for name in entries(repo):
        path = os.path.join(repo, name)
        if os.path.isdir(path):
            lines.append("  " + name + "/")
            for child in entries(path):
                suffix = "/" if os.path.isdir(os.path.join(path, child)) else ""
                lines.append("    " + child + suffix)
        else:
            lines.append("  " + name)
    return lines


def read_text(path):
    """Return a file's text, or None if it isn't readable text.

    Binary files don't belong in the pack, so a null byte near the
    start or a decode failure both count as "not text" here.
    """
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def is_test_file(rel_path):
    """Say whether a repo-relative path looks like a test file.

    We can't know a repo's conventions for sure, so we accept the
    common ones: a test folder, or a name carrying test or spec.
    """
    parts = rel_path.replace(os.sep, "/").split("/")
    if any(part in TEST_DIRS for part in parts[:-1]):
        return True
    base = parts[-1].lower()
    stem = base.rsplit(".", 1)[0]
    return (
        stem.startswith("test_")
        or stem.endswith("_test")
        or ".test." in base
        or ".spec." in base
        or stem in ("test", "spec")
    )


def iter_test_files(repo):
    """Yield repo-relative paths of test files, in sorted order.

    Skipped folders aren't searched, and sorting means the first match
    we report doesn't depend on filesystem order.
    """
    found = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), repo)
            if is_test_file(rel):
                found.append(rel)
    return sorted(found)


def find_test(repo, name):
    """Find the first test file and line containing a test name.

    Returns (rel_path, line_number, context_lines) or None. The context
    is 15 lines in total, centered on the match, and each context line
    is (line_number, text). Binary test files aren't searched.
    """
    half = CONTEXT_LINES // 2
    for rel in iter_test_files(repo):
        text = read_text(os.path.join(repo, rel))
        if text is None:
            continue
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if name in line:
                start = max(0, index - half)
                end = min(len(lines), start + CONTEXT_LINES)
                # Near the end of a file we can't center anymore, so
                # slide the window back to keep 15 lines when we can.
                start = max(0, end - CONTEXT_LINES)
                context = [
                    (i + 1, lines[i]) for i in range(start, end)
                ]
                return rel, index + 1, context
    return None


def numbered(lines):
    """Format (line_number, text) pairs with right-aligned numbers."""
    if not lines:
        return "(empty file)"
    width = len(str(lines[-1][0]))
    return "\n".join(
        "%*d: %s" % (width, number, text) for number, text in lines
    )


def edit_section(repo, rel):
    """Build one edit-file section, returning (rel, body, is_content).

    A missing or binary file isn't an error, it's a clear line in the
    pack. Only real content sections count as cuttable under the cap,
    because cutting a one-line warning wouldn't save anything anyway.
    """
    heading = "### `%s`\n" % rel
    # A path that escapes the repo isn't ours to read.
    full = os.path.normpath(os.path.join(os.path.abspath(repo), rel))
    if os.path.commonpath([full, os.path.abspath(repo)]) != os.path.abspath(repo):
        return rel, heading + "\nMISSING: `%s` is outside the repo, so it isn't included.\n" % rel, False
    if not os.path.isfile(full):
        return rel, heading + "\nMISSING: `%s` does not exist in the repo.\n" % rel, False
    text = read_text(full)
    if text is None:
        return rel, heading + "\nSKIPPED: `%s` is binary, so it isn't included.\n" % rel, False
    lines = list(enumerate(text.splitlines(), start=1))
    body = heading + "\n````\n" + numbered(lines) + "\n````\n"
    return rel, body, True


def tests_section(repo, test_names):
    """Build the failing-tests section. This part is never cut.

    If a name doesn't show up in any test file we say NOT FOUND rather
    than leaving a silent gap the reader can't tell from a bug.
    """
    parts = ["## Tests that fail now and must pass\n"]
    if not test_names:
        parts.append("\nNo failing tests were listed in the spec.\n")
    for name in test_names:
        parts.append("\n### `%s`\n" % name)
        hit = find_test(repo, name)
        if hit is None:
            parts.append(
                "\nNOT FOUND: `%s` does not appear in any test file.\n" % name
            )
        else:
            rel, line_number, context = hit
            parts.append(
                "\nFound in `%s` at line %d:\n\n````\n%s\n````\n"
                % (rel.replace(os.sep, "/"), line_number, numbered(context))
            )
    return "".join(parts)


def build_pack(repo, spec_text, max_chars=DEFAULT_MAX_CHARS):
    """Assemble the whole pack, cutting edit files to fit the cap.

    The largest edit-file section goes first, then the next largest,
    and the pack says what was cut. Test locations aren't cut, ever.
    If the tree alone still doesn't fit after every edit file is gone,
    the tree is trimmed next, since it isn't protected either.
    """
    edit_files, test_names = parse_spec(spec_text)
    header = "# Context pack\n"
    tree = "## Folder tree (depth 2)\n\n````text\n%s\n````\n" % "\n".join(
        build_tree(repo)
    )
    sections = [edit_section(repo, rel) for rel in edit_files]
    tests = tests_section(repo, test_names)
    cut = []

    def assemble(tree_text):
        parts = [header]
        if cut:
            parts.append("\n## Cut to fit the %d character cap\n" % max_chars)
            for rel, size in cut:
                parts.append(
                    "\n- Cut `%s` (%d chars), the largest remaining file section.\n"
                    % (rel, size)
                )
        parts.append("\n" + tree_text)
        parts.append("\n## Files to edit\n")
        if not sections:
            parts.append("\nNo files to edit were listed in the spec.\n")
        for _rel, body, _is_content in sections:
            parts.append("\n" + body)
        parts.append("\n" + tests)
        return "".join(parts)

    pack = assemble(tree)
    while len(pack) > max_chars:
        cuttable = [s for s in sections if s[2]]
        if not cuttable:
            break
        largest = max(cuttable, key=lambda s: len(s[1]))
        sections.remove(largest)
        cut.append((largest[0], len(largest[1])))
        pack = assemble(tree)

    if len(pack) > max_chars:
        # Only the tree is left to give. Trim it line by line, keeping
        # a note, but don't touch the test locations below it.
        tree_lines = tree.splitlines(keepends=True)
        while len(pack) > max_chars and len(tree_lines) > 4:
            tree_lines.pop(-3)
            trimmed = "".join(tree_lines[:-2]) + "... tree trimmed to fit the cap ...\n````\n"
            pack = assemble(trimmed)
    return pack


def main(argv=None):
    """Run the command line tool and return an exit code.

    Usage: context_pack.py REPO SPEC [--out PATH] [--max-chars N]
    The pack doesn't print to stdout, since it isn't meant to be read
    in a terminal; we print where it went and how big it is instead.
    """
    parser = argparse.ArgumentParser(
        description="Build a markdown context pack from a repo and a spec."
    )
    parser.add_argument("repo", help="path to the repo folder")
    parser.add_argument("spec", help="path to the spec text file")
    parser.add_argument(
        "--out", default="context_pack.md", help="where to write the pack"
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help="character cap for the pack (default %(default)s)",
    )
    args = parser.parse_args(argv)
    if args.max_chars <= 0:
        parser.error("--max-chars must be positive")
    if not os.path.isdir(args.repo):
        parser.error("repo folder does not exist: %s" % args.repo)
    spec_text = read_text(args.spec)
    if spec_text is None:
        parser.error("spec file is missing or isn't text: %s" % args.spec)
    pack = build_pack(args.repo, spec_text, max_chars=args.max_chars)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(pack)
    print("Wrote %s (%d chars, cap %d)" % (args.out, len(pack), args.max_chars))
    return 0


if __name__ == "__main__":
    sys.exit(main())
