#!/usr/bin/env python3
r"""Strip private bits out of a trajectory JSON so its shape can be shared.

Usage:
    python3 trajectory_redactor.py trajectory.json
    python3 trajectory_redactor.py trajectory.json --out clean.json
    python3 trajectory_redactor.py trajectory.json --patterns patterns.json
    python3 trajectory_redactor.py trajectory.json --task-id-regex 'TASK-\d+'
    python3 trajectory_redactor.py trajectory.json --in-place

The redacted JSON goes to stdout by default, or to --out. The input
file isn't modified unless you pass --in-place, and --out pointing
back at the input file is refused for the same reason: redaction is
lossy, so it shouldn't happen by accident. Counts by category go to
stderr (or to --report FILE as JSON) so stdout stays valid JSON.
The counts never include the redacted values themselves.

What gets redacted: every string in the document, recursively,
including dict keys. Structure is preserved: same nesting, same
list lengths, same key counts, and numbers, booleans and null pass
through untouched. String lengths don't survive, because a
replacement like [REDACTED:work_paths] isn't the same length as
the path it replaces. If two keys redact to the same string, the
later ones get a " [2]", " [3]" suffix so no entry is silently
dropped.

Built-in categories, applied after your own patterns:

- work_paths: absolute paths under /tmp/work-*, up to the next
  whitespace or quote.
- hidden_tests: names shaped like test_...hidden... or
  hidden_test.... This is a starting guess, not a guarantee: if
  your hidden tests have real names, list them in a patterns file,
  because this tool can't know them.

Task ids don't have a built-in pattern, because there isn't one
shape they all share. Supply yours with --task-id-regex or as a
category in the patterns file. If you don't, task ids pass through
untouched, so don't share the output until you've covered them.

Patterns file format: a JSON object with a "patterns" list. Each
entry needs a "name" and a "pattern" (a Python regular
expression). "replacement" is optional and defaults to
[REDACTED:<name>]; it's inserted literally, so backslashes in it
don't act as group references. "literal": true treats the pattern
as plain text instead of a regex, which is what you want for exact
hidden-test names. Example:

    {
      "patterns": [
        {"name": "task_ids", "pattern": "TASK-\\d+"},
        {"name": "hidden_tests", "pattern": "test_secret_case",
         "literal": true},
        {"name": "hostnames", "pattern": "\\b\\w+\\.internal\\b",
         "replacement": "[HOST]"}
      ]
    }

Order matters: patterns from the file run first, in file order,
then --task-id-regex, then the built-ins, so specific names get
claimed before the generic path pattern can swallow them. Counts
are substitutions per category, so a string hit twice counts
twice. Category names must be unique across the file, the flag and
the built-ins; a clash is an error rather than a silent override.
Pass --no-defaults to drop the built-ins and use only your own
patterns (that needs --patterns or --task-id-regex, since
redacting with no patterns at all would just copy the file).

This is a shape-sharing aid, not a proof that nothing private
remains. It only removes what the patterns match, so read the
output before you publish it.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PatternSpec:
    """One redaction category: a name and what to replace."""

    name: str
    pattern: str
    replacement: str | None = None
    literal: bool = False
    _regex: re.Pattern = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"pattern name must be a non-empty "
                             f"string: {self.name!r}")
        if not isinstance(self.pattern, str) or not self.pattern:
            raise ValueError(f"pattern for {self.name!r} must be a "
                             f"non-empty string: {self.pattern!r}")
        if self.replacement is not None and not isinstance(
                self.replacement, str):
            raise ValueError(f"replacement for {self.name!r} must "
                             f"be a string: {self.replacement!r}")
        source = re.escape(self.pattern) if self.literal else self.pattern
        try:
            regex = re.compile(source)
        except re.error as error:
            raise ValueError(
                f"bad regex for {self.name!r}: {error}") from error
        object.__setattr__(self, "_regex", regex)

    @property
    def replacement_text(self):
        if self.replacement is not None:
            return self.replacement
        return f"[REDACTED:{self.name}]"

    def redact_string(self, text):
        """Return (new_text, substitution_count) for one string."""
        return self._regex.subn(
            lambda _match: self.replacement_text, text)


def default_patterns():
    """Built-in categories: work paths and hidden-test-shaped names."""
    return [
        PatternSpec(
            name="work_paths",
            pattern=r"/tmp/work-[^\s\"']+"),
        PatternSpec(
            name="hidden_tests",
            pattern=r"\btest_[A-Za-z0-9_]*hidden[A-Za-z0-9_]*\b"
                    r"|\bhidden_test[A-Za-z0-9_]*\b"),
    ]


def load_patterns(path):
    """Load a patterns JSON file into a list of PatternSpec.

    The file is an object with a "patterns" list; see the module
    docstring for the format. Anything else is an error that says
    what's wrong, because guessing at a malformed pattern list
    could leave private strings in the output.
    """
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(f"can't read patterns file: {error}") from error
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f"patterns file isn't valid JSON: "
                         f"{error}") from error
    if not isinstance(data, dict) or not isinstance(
            data.get("patterns"), list):
        raise ValueError(
            'patterns file must be a JSON object with a "patterns" '
            'list')
    specs = []
    for index, entry in enumerate(data["patterns"]):
        if not isinstance(entry, dict):
            raise ValueError(
                f"patterns[{index}] must be an object: {entry!r}")
        unknown = set(entry) - {"name", "pattern", "replacement",
                                "literal"}
        if unknown:
            raise ValueError(
                f"patterns[{index}] has unknown keys: "
                f"{sorted(unknown)}")
        if "name" not in entry or "pattern" not in entry:
            raise ValueError(
                f'patterns[{index}] needs "name" and "pattern"')
        literal = entry.get("literal", False)
        if not isinstance(literal, bool):
            raise ValueError(
                f"patterns[{index}] literal must be true or false: "
                f"{literal!r}")
        specs.append(PatternSpec(
            name=entry["name"],
            pattern=entry["pattern"],
            replacement=entry.get("replacement"),
            literal=literal))
    return specs


def build_patterns(file_patterns=(), task_id_regex=None,
                   use_defaults=True):
    """Assemble the ordered pattern list and check for name clashes.

    File patterns first, then the task-id regex, then built-ins.
    """
    specs = list(file_patterns)
    if task_id_regex is not None:
        specs.append(PatternSpec(name="task_ids",
                                 pattern=task_id_regex))
    if use_defaults:
        specs.extend(default_patterns())
    if not specs:
        raise ValueError(
            "no patterns to redact with: pass --patterns or "
            "--task-id-regex, or drop --no-defaults")
    seen = set()
    for spec in specs:
        if spec.name in seen:
            raise ValueError(
                f"duplicate pattern category name: {spec.name!r} "
                f"(rename one of them; names aren't overridden)")
        seen.add(spec.name)
    return specs


def _redact_string(text, specs, counts):
    for spec in specs:
        text, hits = spec.redact_string(text)
        counts[spec.name] += hits
    return text


def redact(obj, specs):
    """Return (redacted_copy, counts) without mutating the input.

    counts maps every category name to its substitution count,
    including zeros, and never holds the redacted values.
    """
    counts = {spec.name: 0 for spec in specs}

    def walk(value):
        if isinstance(value, str):
            return _redact_string(value, specs, counts)
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                new_key = _redact_string(key, specs, counts)
                if new_key in result:
                    suffix = 2
                    while f"{new_key} [{suffix}]" in result:
                        suffix += 1
                    new_key = f"{new_key} [{suffix}]"
                result[new_key] = walk(item)
            return result
        return value

    return walk(obj), counts


def format_counts(counts):
    lines = ["redactions by category (values not shown):"]
    for name, count in counts.items():
        lines.append(f"  {name}: {count}")
    lines.append(f"  total: {sum(counts.values())}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Redact paths, task ids and hidden-test names "
                    "from a trajectory JSON so its shape can be "
                    "shared. Input isn't modified unless "
                    "--in-place is passed.",
        epilog='Patterns file example: {"patterns": '
               '[{"name": "task_ids", "pattern": "TASK-\\\\d+"}, '
               '{"name": "hidden_tests", '
               '"pattern": "test_secret_case", "literal": true}]}')
    parser.add_argument("input",
                        help="trajectory JSON file, or - for stdin")
    parser.add_argument("--out",
                        help="write redacted JSON here instead of "
                             "stdout")
    parser.add_argument("--in-place", action="store_true",
                        help="overwrite the input file (explicit "
                             "opt-in; redaction is lossy)")
    parser.add_argument("--patterns",
                        help="JSON file with extra pattern "
                             "categories (see module docstring)")
    parser.add_argument("--task-id-regex",
                        help="regex matching your task ids, "
                             "redacted as category task_ids")
    parser.add_argument("--no-defaults", action="store_true",
                        help="skip the built-in work_paths and "
                             "hidden_tests categories")
    parser.add_argument("--report",
                        help="write counts by category to this "
                             "file as JSON instead of stderr")
    parser.add_argument("--indent", type=int, default=2,
                        help="JSON indent for the output "
                             "(default 2)")
    args = parser.parse_args(argv)

    try:
        if args.in_place and args.out:
            raise ValueError("--in-place and --out can't be "
                             "combined")
        if args.in_place and args.input == "-":
            raise ValueError("--in-place doesn't work with stdin")
        if args.out and args.input != "-":
            if Path(args.out).resolve() == Path(args.input).resolve():
                raise ValueError(
                    "--out points at the input file; pass "
                    "--in-place if overwriting it is really what "
                    "you want")
        if args.indent < 0:
            raise ValueError("--indent must be at least 0")

        file_patterns = (load_patterns(args.patterns)
                         if args.patterns else [])
        specs = build_patterns(file_patterns, args.task_id_regex,
                               use_defaults=not args.no_defaults)

        if args.input == "-":
            raw = sys.stdin.read()
        else:
            try:
                raw = Path(args.input).read_text(encoding="utf-8")
            except OSError as error:
                raise ValueError(
                    f"can't read input: {error}") from error
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"input isn't valid JSON: {error}") from error

        redacted, counts = redact(data, specs)
        output = json.dumps(redacted, indent=args.indent,
                            ensure_ascii=False) + "\n"

        if args.in_place:
            Path(args.input).write_text(output, encoding="utf-8")
        elif args.out:
            Path(args.out).write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)

        if args.report:
            Path(args.report).write_text(
                json.dumps({"counts": counts,
                            "total": sum(counts.values())},
                           indent=2) + "\n",
                encoding="utf-8")
        else:
            print(format_counts(counts), file=sys.stderr)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
