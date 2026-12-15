#!/usr/bin/env python3
"""Stand-in for the F4 insertion routine, built to be tested.

Usage:
    python3 fake_mini_yaml_patch_test.py mini.yaml
    python3 fake_mini_yaml_patch_test.py mini.yaml --out /tmp/mini_f4.yaml
    python3 fake_mini_yaml_patch_test.py --fake --out /tmp/mini_f4.yaml

The routine it stands in for (queue 12, job 20): read
mini.yaml from the installed package, require the anchor
"## Command Execution Rules" exactly once, take that
line's indentation, insert the F4 block indented the same
before it, and write /tmp/mini_f4.yaml, which both mini
calls then use. This file doesn't read any installed
package; it takes the config text as an argument (or
builds a fake one with --fake) so the insertion can be
tested without the real config. The companion test file
checks the anchor count rule, indentation handling, and
that only one top-level key differs.

The F4 block wording is copied from
mini_F4_must_edit.yaml (OPENED: queue 9 output), where it
sits inside agent.instance_template right before the
anchor. It isn't a placeholder. If the real routine's
block ever drifts from that file, this stand-in drifts
with it and the tests won't notice; that's a flagged gap,
not a silent one.

Where this stand-in is deliberately stricter than the
routine as described, so failures are loud instead of
silent:

- Anchor counting is by whole line: a line whose stripped
  text is exactly the anchor. An anchor mentioned inside
  a longer line doesn't count, and 0 or 2+ anchor lines
  raise instead of inserting nothing or inserting twice.
- If the F4 heading is already present, it raises rather
  than inserting a second copy (the re-run case).
- Tab indentation on the anchor line raises; YAML doesn't
  allow tabs for indentation and copying them would
  produce a config that breaks at load time, far from
  here.
- The result is checked before returning: it must contain
  the block exactly once and be longer than the input.
  A routine that "succeeded" while inserting nothing
  can't pass that check.

Blank lines inside the inserted block stay blank (no
trailing indentation), matching how the block sits in the
opened F4 config. The input's final-newline shape is
preserved. CRLF input isn't handled specially and is
UNTESTED; the anchor line would carry a stray carriage
return in its stripped text comparison only if lines are
split without universal newlines, which read_text avoids.

UNTESTED against the real installed mini.yaml: that file
was NOT OPENED here. Only the fake config and the opened
F4 config shape back these claims.

Exit codes: 0 = block inserted and output written
Exit codes: 1 = insertion refused (anchor count, block already present, tab indent)
Exit codes: 2 = bad input (missing file, unwritable output)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ANCHOR = "## Command Execution Rules"
F4_HEADING = "## Required change before submitting"
F4_BLOCK = """\
## Required change before submitting

You must change at least one non-test file to solve this task, and you must show the output of `git diff --stat` before you submit. If that output is empty, or if it lists only test files, you haven't finished yet, so don't submit.

If the visible tests already pass, don't conclude that the code is already correct. The task text still describes behavior that's missing, so find that behavior and implement it, then check `git diff --stat` again before submitting.
"""


class InsertionRefused(Exception):
    """The insertion can't be done safely; nothing was written."""


def fake_mini_yaml(indent="    "):
    """A fake mini.yaml shaped like the opened F4 config.

    Top-level keys agent/environment/model; the anchor sits
    inside agent.instance_template at the given indent.
    """
    lines = [
        "agent:",
        "  system_template: |",
        "    You are a helpful assistant.",
        "  instance_template: |",
        f"{indent}Please solve this issue.",
        "",
        f"{indent}## Recommended Workflow",
        "",
        f"{indent}1. Analyze the codebase",
        "",
        f"{indent}{ANCHOR}",
        "",
        f"{indent}You issue at least one command.",
        "  step_limit: 60",
        "environment:",
        "  timeout: 120",
        "model:",
        "  observation_template: |",
        "    {{ output.output }}",
    ]
    return "\n".join(lines) + "\n"


def insert_f4_block(text, block=F4_BLOCK):
    """Config text with the F4 block inserted before the anchor.

    Raises InsertionRefused when the anchor doesn't appear
    exactly once as a whole line, when the block heading
    is already present, or when the anchor is tab-indented.
    Never returns text without the block in it.
    """
    lines = text.split("\n")
    anchor_at = [i for i, line in enumerate(lines)
                 if line.strip() == ANCHOR]
    if len(anchor_at) != 1:
        raise InsertionRefused(
            f"anchor {ANCHOR!r} found {len(anchor_at)} "
            "time(s) as a whole line; exactly once required, "
            "inserting nothing")
    if any(line.strip() == F4_HEADING for line in lines):
        raise InsertionRefused(
            f"{F4_HEADING!r} is already present; refusing "
            "to insert the F4 block twice")
    index = anchor_at[0]
    indent = lines[index][:len(lines[index])
                           - len(lines[index].lstrip())]
    if "\t" in indent:
        raise InsertionRefused(
            "anchor line is tab-indented; YAML indentation "
            "can't use tabs, refusing to copy it")
    block_lines = [
        indent + line if line.strip() else ""
        for line in block.rstrip("\n").split("\n")]
    # One blank line between the block and the anchor,
    # matching the opened F4 config.
    result = "\n".join(
        lines[:index] + block_lines + [""] + lines[index:])
    if result.count(F4_HEADING) != 1 or len(result) <= len(text):
        raise InsertionRefused(
            "post-insertion check failed; refusing to "
            "return text that may not contain the block")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Insert the F4 must-edit block before "
                    "the Command Execution Rules anchor, "
                    "failing loud on any doubt.")
    parser.add_argument("config", nargs="?",
                        help="mini.yaml to read (omit with --fake)")
    parser.add_argument("--fake", action="store_true",
                        help="use the built-in fake config")
    parser.add_argument("--out", default="/tmp/mini_f4.yaml",
                        help="output path (default "
                             "/tmp/mini_f4.yaml, as the real "
                             "routine writes)")
    args = parser.parse_args(argv)
    if args.fake == bool(args.config):
        print("error: give a config path or --fake, not both "
              "and not neither", file=sys.stderr)
        return 2
    if args.fake:
        text = fake_mini_yaml()
    else:
        try:
            text = Path(args.config).read_text(encoding="utf-8")
        except OSError as error:
            print(f"error: can't read {args.config}: {error}",
                  file=sys.stderr)
            return 2
    try:
        result = insert_f4_block(text)
    except InsertionRefused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    try:
        Path(args.out).write_text(result, encoding="utf-8")
    except OSError as error:
        print(f"error: can't write {args.out}: {error}",
              file=sys.stderr)
        return 2
    print(f"inserted F4 block before {ANCHOR!r}; "
          f"wrote {args.out} ({len(result)} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
