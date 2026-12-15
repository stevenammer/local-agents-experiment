#!/usr/bin/env python3
"""Lint a mini-swe-agent YAML config without a YAML parser.

Usage:
    python3 config_lint.py mini_F0_baseline.yaml

Checks, line by line:
- tab characters (YAML doesn't allow them for indentation, and a
  tab inside template text is worth a look either way),
- duplicate keys at the same level under the same parent,
- unknown top-level keys (the known list is agent, model,
  environment, run),
- Jinja braces that don't balance: {{ }}, {% %}, and {# #},
  including the {%- and -%} spellings.

It's a small line-based checker on purpose, because a yaml module
isn't guaranteed to be installed. That buys portability and costs
accuracy, so here's what it doesn't do. It doesn't parse flow
mappings or flow lists ({a: 1}, [1, 2]), anchors, aliases, tags,
or multi-document files. Quoted keys and keys with a colon inside
quotes aren't handled. A plain scalar wrapped over several lines
is treated as separate lines, so a wrapped line that looks like
"key: value" could be flagged as a key. Block scalars (| and >)
are handled: their content isn't read as keys, since template
text is full of colons. List items get a fresh scope each, which
is an approximation for lists of mappings. Comment lines don't
count for keys or Jinja braces, since headers talk about both.

A clean result means these four checks didn't fire. It doesn't
mean mini-swe-agent will load the file, and it says nothing about
whether the values are right. Configs checked this way are still
UNTESTED until something actually runs them.

Exit codes: 0 = no problems found, 1 = problems found (listed on
stdout), 2 = the file can't be read.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KNOWN_TOP_LEVEL = ("agent", "model", "environment", "run")
KEY_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:(?:\s+(.*))?$")
BLOCK_SCALAR = re.compile(r"^[|>][+-]?\d*\s*(?:#.*)?$")
JINJA_TOKEN = re.compile(r"\{\{-?|\{%-?|\{#-?|-?\}\}|-?%\}|-?#\}")
JINJA_PAIRS = {"{{": "}}", "{%": "%}", "{#": "#}"}
JINJA_CLOSERS = {v: k for k, v in JINJA_PAIRS.items()}


def _jinja_problems(lines):
    """Unbalanced Jinja braces, with line numbers."""
    problems = []
    stack = []  # (opener, line number)
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith("#"):
            continue  # headers talk about braces; they aren't code
        for match in JINJA_TOKEN.finditer(line):
            token = match.group(0).replace("-", "")
            if token in JINJA_PAIRS:
                stack.append((token, number))
            elif not stack:
                problems.append(
                    f"line {number}: Jinja closer {token} with "
                    "nothing open, so the braces don't balance")
            elif stack[-1][0] != JINJA_CLOSERS[token]:
                opener, opened = stack.pop()
                problems.append(
                    f"line {number}: Jinja closer {token} doesn't "
                    f"match {opener} opened on line {opened}")
            else:
                stack.pop()
    for opener, opened in stack:
        problems.append(
            f"line {opened}: Jinja {opener} is never closed, so "
            "the braces don't balance")
    return problems


def lint(text):
    """Problem strings for one config's text; empty means clean."""
    lines = text.splitlines()
    problems = []
    for number, line in enumerate(lines, start=1):
        if "\t" in line:
            where = ("in the indentation" if line[:1] in "\t "
                     and line.lstrip(" ").startswith("\t")
                     else "in the line")
            problems.append(
                f"line {number}: tab character {where}; YAML "
                "doesn't allow tabs for indentation")

    seen = {}        # (parent path, indent) -> {key: first line}
    ancestors = []   # (indent, key) stack
    block_indent = None  # indent of the key owning a block scalar
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if block_indent is not None:
            indent = len(line) - len(line.lstrip(" "))
            if not stripped or indent > block_indent:
                continue  # template text, not keys
            block_indent = None
        if not stripped or stripped.startswith("#") \
                or stripped in ("---", "..."):
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = stripped
        if body.startswith("- "):
            # A new list item gets a fresh scope, so sibling items
            # with the same keys don't read as duplicates.
            seen = {scope: keys for scope, keys in seen.items()
                    if scope[1] <= indent}
            ancestors = [(i, k) for i, k in ancestors if i <= indent]
            body = body[2:].strip()
            indent += 2
        match = KEY_LINE.match(body)
        if not match:
            continue
        key, value = match.group(1), (match.group(2) or "").strip()
        while ancestors and ancestors[-1][0] >= indent:
            ancestors.pop()
        if indent == 0 and key not in KNOWN_TOP_LEVEL:
            problems.append(
                f"line {number}: unknown top-level key {key!r}; "
                f"the known list is {', '.join(KNOWN_TOP_LEVEL)}")
        scope = (tuple(k for _, k in ancestors), indent)
        keys = seen.setdefault(scope, {})
        if key in keys:
            problems.append(
                f"line {number}: duplicate key {key!r} at this "
                f"level; it first shows up on line {keys[key]}")
        else:
            keys[key] = number
        ancestors.append((indent, key))
        if BLOCK_SCALAR.match(value):
            block_indent = indent
    problems.extend(_jinja_problems(lines))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Line-based lint for a mini-swe-agent YAML "
                    "config: tabs, duplicate keys, unknown "
                    "top-level keys, unbalanced Jinja braces.")
    parser.add_argument("config", help="YAML config to check")
    args = parser.parse_args(argv)
    try:
        text = Path(args.config).read_text(encoding="utf-8")
    except OSError as error:
        print(f"error: can't read {args.config}: {error}",
              file=sys.stderr)
        return 2
    problems = lint(text)
    if problems:
        for problem in problems:
            print(problem)
        print(f"{len(problems)} problem(s) in {args.config}")
        return 1
    print(f"{args.config}: no problems found by these checks. "
          "That doesn't mean it loads; it's UNTESTED until run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
