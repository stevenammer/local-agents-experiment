#!/usr/bin/env python3
"""Catch fixes lost between two versions of a notebook.

Usage:
    python3 nb_regress.py [--strict-pins] OLDER.ipynb NEWER.ipynb CHECKS.json

The checks file is a JSON list of checks, or an object wrapping that list
under a "checks" key. Each check has a name and exactly one of "literal"
(a plain string) or "regex" (a regular expression). Both must appear in
code cells only; markdown cells don't count. A cell's source may be one
string or a list of lines, as notebooks store it either way.

    [{"name": "filter kept", "literal": "keep_me()"},
     {"name": "server killed", "regex": "kill.*server"}]

Output is one line per check, then one line per changed pin, then a
final PASS or FAIL:

    KEPT filter kept
    LOST server killed
    MISSING-IN-BOTH some check that wasn't in the older notebook either
    PIN CHANGED PIN: 'v3' -> 'v5'
    FAIL

Decisions worth knowing:

- MISSING-IN-BOTH means the check is absent from both notebooks, so it
  wasn't lost in this step. It still prints FAIL and exits 1: this is a
  pre-run guard, and a must-keep check that isn't in the newer notebook
  mustn't pass just because it was already missing before.
- An empty checks list is bad input and exits 2, since a guard that
  checks nothing shouldn't report PASS.
- A pin is a line shaped NAME = 'value' (single or double quotes) where
  NAME is all caps. Pins present in only one notebook count as changed
  and show as (absent) on the missing side. If a pin is assigned more
  than once, the last assignment wins, matching how the notebook runs.
- Changed pins are reported but don't fail the run on their own, since
  version bumps are usually intentional. With --strict-pins they do
  fail the run, for callers who don't want any pin drift at all.
- Exit codes: 0 on PASS, 1 on FAIL (any LOST or MISSING-IN-BOTH, or a
  changed pin under --strict-pins), 2 on bad input (missing or invalid
  files, malformed or empty checks, a bad regex), with the reason on
  stderr.
"""

import argparse
import json
import re
import sys

PIN_RE = re.compile(r"""^\s*([A-Z][A-Z0-9_]*)\s*=\s*(['"])(.*?)\2\s*(?:#.*)?$""")


class InputError(Exception):
    """Bad input file or checks; reported on stderr with exit code 2."""


def load_json(path, what):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise InputError(f"can't read {what} {path}: {exc.strerror or exc}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"{what} {path} isn't valid JSON: {exc}") from exc


def code_cell_texts(notebook, path):
    """Return the source text of each code cell, markdown excluded."""
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
        raise InputError(f"notebook {path} has no cells list")
    texts = []
    for cell in notebook["cells"]:
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        if isinstance(source, str):
            texts.append(source)
        elif isinstance(source, list) and all(isinstance(s, str) for s in source):
            texts.append("".join(source))
        else:
            raise InputError(f"notebook {path} has a code cell with a bad source")
    return texts


def load_checks(path):
    """Load and validate checks, compiling regexes up front."""
    data = load_json(path, "checks file")
    if isinstance(data, dict):
        data = data.get("checks")
    if not isinstance(data, list):
        raise InputError(
            f"checks file {path} must hold a list, or an object with a checks list"
        )
    if not data:
        raise InputError(f"checks file {path} doesn't declare any checks")
    checks = []
    seen = set()
    for index, item in enumerate(data):
        where = f"check {index + 1} in {path}"
        if not isinstance(item, dict):
            raise InputError(f"{where} isn't an object")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"{where} has no name")
        if name in seen:
            raise InputError(f"duplicate check name {name!r} in {path}")
        seen.add(name)
        has_literal = "literal" in item
        has_regex = "regex" in item
        if has_literal == has_regex:
            raise InputError(f"check {name!r} needs exactly one of literal or regex")
        kind = "literal" if has_literal else "regex"
        value = item[kind]
        if not isinstance(value, str) or not value:
            raise InputError(f"check {name!r} has an empty or non-string {kind}")
        pattern = None
        if kind == "regex":
            try:
                pattern = re.compile(value)
            except re.error as exc:
                raise InputError(f"check {name!r} has a bad regex: {exc}") from exc
        checks.append({"name": name, "kind": kind, "value": value, "pattern": pattern})
    return checks


def check_present(check, texts):
    if check["kind"] == "literal":
        return any(check["value"] in text for text in texts)
    return any(check["pattern"].search(text) for text in texts)


def extract_pins(texts):
    """Map pin name to value, in first-appearance order; last value wins."""
    pins = {}
    for text in texts:
        for line in text.splitlines():
            match = PIN_RE.match(line)
            if match:
                pins[match.group(1)] = match.group(3)
    return pins


def format_pin(value):
    return "(absent)" if value is None else f"'{value}'"


def run(older_path, newer_path, checks_path, out, strict_pins=False):
    older_texts = code_cell_texts(load_json(older_path, "notebook"), older_path)
    newer_texts = code_cell_texts(load_json(newer_path, "notebook"), newer_path)
    checks = load_checks(checks_path)

    failed = False
    for check in checks:
        if check_present(check, newer_texts):
            status = "KEPT"
        elif check_present(check, older_texts):
            status = "LOST"
            failed = True
        else:
            status = "MISSING-IN-BOTH"
            failed = True
        print(f"{status} {check['name']}", file=out)

    older_pins = extract_pins(older_texts)
    newer_pins = extract_pins(newer_texts)
    names = list(older_pins) + [n for n in newer_pins if n not in older_pins]
    for name in names:
        old, new = older_pins.get(name), newer_pins.get(name)
        if old != new:
            if strict_pins:
                failed = True
            print(
                f"PIN CHANGED {name}: {format_pin(old)} -> {format_pin(new)}",
                file=out,
            )

    print("FAIL" if failed else "PASS", file=out)
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check that must-keep code survived into a newer notebook."
    )
    parser.add_argument("older", help="older .ipynb path")
    parser.add_argument("newer", help="newer .ipynb path")
    parser.add_argument("checks", help="checks JSON path")
    parser.add_argument(
        "--strict-pins",
        action="store_true",
        help="fail the run if any pin changed, instead of only reporting it",
    )
    args = parser.parse_args(argv)
    try:
        return run(
            args.older, args.newer, args.checks, sys.stdout,
            strict_pins=args.strict_pins,
        )
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
