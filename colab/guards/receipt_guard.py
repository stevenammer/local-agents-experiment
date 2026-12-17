#!/usr/bin/env python3
"""Refuse a run whose receipt doesn't match the declared setup.

Usage:
    receipt_guard.py RECEIPT_JSON DECLARED_JSON

The declared file is a flat JSON object. Each declared field gets one
output line: MATCH, DIFF (declared vs found), or NOT RECORDED. A final
line prints OK or REFUSE. Exit code is 0 on OK, 1 on any DIFF or NOT
RECORDED, and 2 on a usage, file, or JSON error.

Design decisions:
- An empty declared file is a usage error and exits 2, since a guard
  that declares nothing shouldn't report OK.
- Scalar declared values compare for equality with the receipt's same
  key, and the comparison is strict about types: 1, 1.0 and true aren't
  equal to each other, even though Python would happily equate some of
  them. The same strictness applies to items in a declared list.
- A declared list under "server_flags" (or "required_server_flags") means
  each flag string must appear in receipt["server_log_head"] as a whole
  token, so "--port" doesn't match "--port-extra", while both
  "--flag value" and "--flag=value" count as present. That field still
  gets one line; a DIFF lists only the missing flags and the log head
  itself is never printed. If "server_log_head" is missing or isn't a
  string, the field is NOT RECORDED.
- Any other declared list means the receipt value must be a list holding
  every declared item; a DIFF names only the missing items.
- Fields the declared file doesn't name are never printed, so long logs
  or other receipt bulk can't leak into the output.
- Printed declared/found values are truncated, so one long value can't
  flood the output either.
"""

import json
import re
import sys

MAX_VALUE_LEN = 80
FLAG_KEYS = ("server_flags", "required_server_flags")


def short(value):
    """Render a value for output, truncated to a sane length."""
    text = repr(value)
    if len(text) > MAX_VALUE_LEN:
        text = text[: MAX_VALUE_LEN - 3] + "..."
    return text


def strict_equal(declared, found):
    """Equality that won't equate 1, 1.0 and True with each other.

    Python's plain == treats True as 1 (bool is a subclass of int) and
    1 as 1.0, so the types have to match before the values are compared.
    Lists and objects compare item by item under the same rule, so a
    nested true can't sneak past a declared 1 either.
    """
    if type(declared) is not type(found):
        return False
    if isinstance(declared, dict):
        return declared.keys() == found.keys() and all(
            strict_equal(declared[key], found[key]) for key in declared
        )
    if isinstance(declared, list):
        return len(declared) == len(found) and all(
            strict_equal(item, other) for item, other in zip(declared, found)
        )
    return declared == found


def flag_present(flag, log_head):
    """True if flag shows up in the log head as a whole token.

    The characters either side can't be letters, digits, underscores or
    hyphens, so "--port" doesn't match inside "--port-extra" or
    "--port2", while "--port 8080", "--port=8080" and a flag sitting at
    either end of the string all count.
    """
    pattern = r"(?<![A-Za-z0-9_-])" + re.escape(flag) + r"(?![A-Za-z0-9_-])"
    return re.search(pattern, log_head) is not None


def load_object(path, label):
    """Load a JSON file that must hold an object, or raise ValueError."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"can't read {label} file {path!r}: {exc.strerror or exc}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} file {path!r} isn't valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ValueError(f"{label} file {path!r} must hold a JSON object")
    return data


def check_field(key, declared, receipt):
    """Return (line, ok) for one declared field."""
    if key in FLAG_KEYS:
        if not isinstance(declared, list) or not all(
            isinstance(flag, str) for flag in declared
        ):
            raise ValueError(f"declared {key!r} must be a list of flag strings")
        log_head = receipt.get("server_log_head")
        if not isinstance(log_head, str):
            return f"NOT RECORDED {key}", False
        missing = [flag for flag in declared if not flag_present(flag, log_head)]
        if missing:
            return f"DIFF {key}: missing={short(missing)}", False
        return f"MATCH {key}", True

    if key not in receipt:
        return f"NOT RECORDED {key}", False
    found = receipt[key]

    if isinstance(declared, list):
        if not isinstance(found, list):
            return (
                f"DIFF {key}: declared={short(declared)} found={short(found)}",
                False,
            )
        missing = [
            item
            for item in declared
            if not any(strict_equal(item, other) for other in found)
        ]
        if missing:
            return f"DIFF {key}: missing={short(missing)}", False
        return f"MATCH {key}", True

    if strict_equal(declared, found):
        return f"MATCH {key}", True
    return f"DIFF {key}: declared={short(declared)} found={short(found)}", False


def check(receipt, declared):
    """Return (output lines, ok) comparing receipt against declared."""
    lines = []
    ok = True
    for key, value in declared.items():
        line, field_ok = check_field(key, value, receipt)
        lines.append(line)
        ok = ok and field_ok
    lines.append("OK" if ok else "REFUSE")
    return lines, ok


def main(argv):
    if len(argv) != 3:
        print("usage: receipt_guard.py RECEIPT_JSON DECLARED_JSON", file=sys.stderr)
        return 2
    try:
        receipt = load_object(argv[1], "receipt")
        declared = load_object(argv[2], "declared-setup")
        if not declared:
            raise ValueError(
                f"declared-setup file {argv[2]!r} doesn't declare any fields"
            )
        lines, ok = check(receipt, declared)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
