#!/usr/bin/env python3
r"""Strip private bits out of a trajectory JSON so its shape can be shared.

Usage:
    python3 trajectory_redactor.py trajectory.json
    python3 trajectory_redactor.py trajectory.json --out clean.json
    python3 trajectory_redactor.py trajectory.json --patterns patterns.json
    python3 trajectory_redactor.py trajectory.json --task-id-regex 'TASK-\d+'
    python3 trajectory_redactor.py trajectory.json --in-place

Exit codes: 0 = redacted output written
Exit codes: 2 = bad input or output error, nothing written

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

- secrets: common token shapes, such as cloud access keys,
  GitHub tokens, JWTs, bearer and basic auth headers, private
  key blocks, credentialed connection strings, and quoted
  password assignments.
- emails: addresses including plus tags and subdomains, and
  the percent-encoded form (name%40example.com).
- home_paths: /home/<user>/..., /Users/<user>/..., /root/...,
  C:\\Users\\<user>\\..., ~/..., ~user/..., UNC paths, and the
  escaped-slash and percent-encoded forms of the Unix ones,
  up to the next whitespace or quote.
- work_paths: absolute paths under /tmp/work-* or /tmp/work_*,
  /private/tmp/work-*, and /var/folders/..., up to the next
  whitespace or quote.
- hidden_tests: names shaped like test_...hidden... or
  hidden_test..., in any letter case, with hyphens allowed.
  This is a starting guess, not a guarantee: if your hidden
  tests have real names, list them in a patterns file, because
  this tool can't know them.
- task_id_shapes: two narrow id shapes, TASK-<digits> and the
  owner__repo-<digits> form. That's all: there isn't one shape
  task ids all share, so yours may not match either. Supply
  yours with --task-id-regex or as a category in the patterns
  file. The CLI warns on stderr when you haven't, because ids
  in other shapes pass through untouched.
- encoded: base64 or hex blobs whose decoded text matches one
  of the patterns above (yours included). The whole blob is
  replaced, since leaving it would leave the secret readable
  to anyone who decodes it.

Zero-width characters are stripped from every string before
matching, so an address with an invisible character inside it
doesn't dodge the email pattern. That changes strings that
legitimately carry those characters; it's the safer trade for
a sharing tool.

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
import base64
import binascii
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


# A path separator as it shows up raw, JSON-escaped, unicode-
# escaped, or percent-encoded inside trajectory text.
_SEP = r"(?:/|\\/|\\u002[fF]|%2[fF])"

# Common secret shapes. The lookbehinds keep a shape glued to a
# longer word (task-... holding an sk- inside it) from firing.
_SECRETS_PATTERN = (
    r"(?is)-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r".*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}\b"
    r"|(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{36,}"
    r"|github_pat_[A-Za-z0-9_]{20,})"
    r"|(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{8,}"
    r"\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}"
    r"|\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"
    r"|\bbasic\s+(?=[A-Za-z0-9+/=]*[0-9+/=])"
    r"[A-Za-z0-9+/]{12,}={0,2}"
    r"|(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|(?<![A-Za-z0-9])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}"
    r"|://[^\s/:@]+:[^\s/@]+@[^\s/:]+(?::\d+)?"
    r"|\b(?:password|passwd|secret|api[_-]?key|access[_-]?token"
    r"|auth[_-]?token)\s*[:=]\s*(?:'[^']{4,}'|\"[^\"]{4,}\")"
    r"|(?-i:^[ \t]*(?:export[ \t]+)?[A-Z0-9_]*"
    r"(?:PASSWORD|SECRET|TOKEN|API_KEY)[A-Z0-9_]*[ \t]*=[ \t]*\S+)"
)


def default_patterns():
    """Built-in categories, in the order they're applied."""
    return [
        PatternSpec(name="secrets", pattern=_SECRETS_PATTERN),
        PatternSpec(
            name="emails",
            pattern=r"[\w.+-]{1,64}(?:@|%40)(?:[\w-]{1,63}\.)+[A-Za-z]{2,}"
                    r"|[\w.+-]{1,64}(?:@|%40)(?:[\w-]{1,63}%2[eE])+"
                    r"[A-Za-z]{2,}"),
        PatternSpec(
            name="home_paths",
            pattern=_SEP + r"(?:home|Users)" + _SEP + r"[^\s\"']+"
                    r"|" + _SEP + r"root" + _SEP + r"[^\s\"']+"
                    r"|[A-Za-z]:\\Users\\[^\s\"']+"
                    r"|[A-Za-z]:/Users/[^\s\"']+"
                    r"|~[\w.-]*/[^\s\"']+"
                    r"|\\\\[\w.-]+\\[^\s\"']+"),
        PatternSpec(
            name="work_paths",
            pattern=r"(?:/private)?/tmp/work[-_][^\s\"']+"
                    r"|/var/folders/[^\s\"']+"
                    r"|%2[fF]tmp%2[fF]work[-_][^\s\"']+"),
        PatternSpec(
            name="hidden_tests",
            pattern=r"(?i)\btest[_-][A-Za-z0-9_-]*hidden"
                    r"[A-Za-z0-9_-]*\b"
                    r"|\bhidden[_-]test[A-Za-z0-9_-]*\b"
                    r"|\btests?[_-]hidden[A-Za-z0-9_-]*\b"),
        PatternSpec(
            name="task_id_shapes",
            pattern=r"\bTASK-\d+\b"
                    r"|\b[\w.-]{1,64}__[\w.-]{1,64}-\d+\b"),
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


_ZERO_WIDTH = dict.fromkeys(
    map(ord, "\u200b\u200c\ufeff"), None)
_BLOB_RE = re.compile(r"[A-Za-z0-9+/=_-]{20,8192}")


def _decoded_matches(token, specs):
    """True if a base64 or hex blob decodes to a pattern match."""
    candidates = []
    if re.fullmatch(r"[0-9a-fA-F]+", token) \
            and len(token) % 2 == 0 and len(token) >= 32:
        try:
            candidates.append(bytes.fromhex(token))
        except ValueError:
            pass
    padded = token.rstrip("=")
    padded += "=" * (-len(padded) % 4)
    try:
        candidates.append(base64.b64decode(
            padded.translate(str.maketrans("-_", "+/"))))
    except (binascii.Error, ValueError):
        pass
    for raw in candidates:
        decoded = raw.decode("utf-8", errors="ignore")
        if len(decoded) < 4:
            continue
        printable = sum(1 for char in decoded
                        if char.isprintable() or char in "\n\t")
        if printable / len(decoded) < 0.9:
            continue
        if any(spec._regex.search(decoded) for spec in specs):
            return True
    return False


def _redact_string(text, specs, counts):
    text = text.translate(_ZERO_WIDTH)
    for spec in specs:
        text, hits = spec.redact_string(text)
        counts[spec.name] += hits

    def replace_blob(match):
        if _decoded_matches(match.group(0), specs):
            counts["encoded"] += 1
            return "[REDACTED:encoded]"
        return match.group(0)

    return _BLOB_RE.sub(replace_blob, text)


def redact(obj, specs):
    """Return (redacted_copy, counts) without mutating the input.

    counts maps every category name to its substitution count,
    including zeros, and never holds the redacted values.
    """
    counts = {spec.name: 0 for spec in specs}
    counts.setdefault("encoded", 0)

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
                        help="skip the built-in categories "
                             "(secrets, emails, home_paths, "
                             "work_paths, hidden_tests, "
                             "task_id_shapes)")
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

        if not args.task_id_regex and not any(
                spec.name in ("task_ids", "task_id_shapes")
                for spec in file_patterns):
            print("warning: no --task-id-regex and no task_ids "
                  "category in the patterns file; only the "
                  "built-in TASK-<digits> and owner__repo-<digits> "
                  "shapes are covered, and task ids in any other "
                  "shape pass through untouched", file=sys.stderr)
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
