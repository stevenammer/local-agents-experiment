#!/usr/bin/env python3
"""Print a line-level diff of two YAML configs and count changed keys.

This tool exists to enforce one-change-per-arm experiments: it doesn't
just show what changed, it fails if more than N top-level keys differ.

There's no YAML parser here, and that's deliberate. The tool only needs
top-level keys, so it reads them straight off the text with the standard
library alone and never depends on PyYAML being installed.

How top-level keys are found:
  - A top-level key is a line that starts at column 0 and looks like
    "key:" or "key: value". Simple keys made of letters, digits,
    underscores, hyphens and dots are supported, and so are single or
    double quoted keys. Keys with spaces in them aren't supported.
  - Every following line belongs to that key until the next top-level
    key starts. That includes indented lines, and it also includes
    column-0 list items such as "- item", because YAML allows a list
    under a key to sit at column 0.
  - A key differs if its block of lines differs between the two files,
    or if it exists in only one of them. A change buried in nested
    lines therefore counts as a change to its top-level key.
  - If a top-level key appears twice in one file, its blocks are joined
    together in order for the comparison, so a change in either block
    counts. Nothing gets silently dropped.
  - Meaningful lines before the first top-level key form a "<preamble>"
    block, so a change there can't sneak past the limit. Reordering
    keys without changing any block doesn't count as a difference,
    though the line diff still shows the move.

How comments and blank lines are handled:
  - Blank lines, comment-only lines (the first non-space character is
    "#") and document markers ("---" and "...") don't count toward the
    limit, because they don't change what the config means. They still
    appear in the printed diff, so you can see them.
  - A commented-out key such as "# agent:" isn't a key.
  - Changing an inline comment on a value line, as in "timeout: 120",
    does count, because the value line itself changed. That's the
    conservative choice and it keeps the rule simple: whole lines are
    compared as written, apart from trailing whitespace.

Exit codes: 0 if the number of differing top-level keys is within the
limit, 1 if it's over the limit, 2 on a usage error or if a file can't
be read.
"""

import argparse
import difflib
import re
import sys
from pathlib import Path

PREAMBLE_KEY = "<preamble>"

# A top-level key starts at column 0, so this pattern is anchored and
# doesn't allow leading whitespace. The colon must be followed by a
# space or the end of the line, which matches how YAML mappings work.
KEY_PATTERN = re.compile(
    r"""^(?:"([^"]+)"|'([^']+)'|([A-Za-z0-9_][A-Za-z0-9_.-]*))\s*:(?:\s|$)"""
)


def top_level_key(line: str) -> str | None:
    """Return the top-level key a line starts, or None if it doesn't."""
    if not line or line[0].isspace() or line.startswith("#"):
        return None
    match = KEY_PATTERN.match(line)
    if match is None:
        return None
    # Exactly one of the three groups matched: double quoted, single
    # quoted, or plain.
    for group in match.groups():
        if group is not None:
            return group
    return None


def is_ignorable(line: str) -> bool:
    """Return True for lines that don't count toward the key limit.

    Blank lines, comment-only lines and document markers don't change
    what a config means, so they're left out of the comparison. They
    still show up in the printed diff.
    """
    stripped = line.strip()
    return stripped == "" or stripped.startswith("#") or stripped in ("---", "...")


def parse_blocks(text: str) -> dict[str, tuple[str, ...]]:
    """Group a config's meaningful lines under their top-level keys.

    The result maps each top-level key to the tuple of its lines, in
    file order, with trailing whitespace removed. Ignorable lines (see
    is_ignorable) aren't included. Lines before the first key go under
    PREAMBLE_KEY, and that entry is dropped if it ends up empty.
    """
    blocks: dict[str, list[str]] = {}
    current = PREAMBLE_KEY
    for line in text.splitlines():
        key = top_level_key(line)
        if key is not None:
            current = key
            # Create the entry now so the key exists even if every line
            # under it turns out to be a comment. A repeated key reuses
            # its entry, so its blocks join together in order.
            blocks.setdefault(current, [])
        if is_ignorable(line):
            continue
        blocks.setdefault(current, []).append(line.rstrip())
    if not blocks.get(PREAMBLE_KEY):
        blocks.pop(PREAMBLE_KEY, None)
    return {key: tuple(lines) for key, lines in blocks.items()}


def differing_keys(
    first: dict[str, tuple[str, ...]],
    second: dict[str, tuple[str, ...]],
) -> list[str]:
    """Return the top-level keys whose blocks differ between two configs.

    Keys keep the order they appear in the first file, and keys that
    only exist in the second file follow in their own order.
    """
    ordered_keys = list(first) + [key for key in second if key not in first]
    return [key for key in ordered_keys if first.get(key) != second.get(key)]


def print_diff(first_text: str, second_text: str, first_name: str, second_name: str) -> None:
    """Print a unified line-level diff of the two configs to stdout."""
    diff_lines = difflib.unified_diff(
        first_text.splitlines(),
        second_text.splitlines(),
        fromfile=first_name,
        tofile=second_name,
        lineterm="",
    )
    for line in diff_lines:
        print(line)


def read_config(path: str) -> str:
    """Read a config file as UTF-8 text, letting errors propagate."""
    return Path(path).read_text(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Print a line-level diff of two YAML configs and fail if "
            "more than N top-level keys differ. Comment-only lines and "
            "blank lines show in the diff but don't count toward N."
        ),
        epilog=(
            "Exit codes: 0 within the limit, 1 over the limit, "
            "2 on a usage error or if a file can't be read."
        ),
    )
    parser.add_argument(
        "--max-keys",
        type=int,
        default=1,
        metavar="N",
        help="maximum number of differing top-level keys allowed (default: 1)",
    )
    parser.add_argument("first", help="the first YAML config file")
    parser.add_argument("second", help="the second YAML config file")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the tool and return its exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_keys < 0:
        # parser.error prints usage to stderr and exits with code 2.
        parser.error("--max-keys can't be negative")

    texts = []
    for path in (args.first, args.second):
        try:
            texts.append(read_config(path))
        except (OSError, UnicodeDecodeError) as error:
            print(f"error: can't read {path}: {error}", file=sys.stderr)
            return 2
    first_text, second_text = texts

    print_diff(first_text, second_text, args.first, args.second)

    changed = differing_keys(parse_blocks(first_text), parse_blocks(second_text))
    if changed:
        print(f"Differing top-level keys ({len(changed)}): {', '.join(changed)}")
    else:
        print("No differing top-level keys.")

    if len(changed) > args.max_keys:
        print(
            f"FAIL: {len(changed)} differing top-level key(s) "
            f"exceeds the limit of {args.max_keys}."
        )
        return 1
    print(
        f"OK: {len(changed)} differing top-level key(s), "
        f"limit is {args.max_keys}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
