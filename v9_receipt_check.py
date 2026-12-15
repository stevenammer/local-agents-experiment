#!/usr/bin/env python3
"""Gate a v9 canary run from its receipt and two canary scripts. v3.

Usage:
    python3 v9_receipt_check.py RECEIPT V9_CANARY V8_CANARY

It prints exactly one verdict line: "PROCEED", or
"REJECT: <reason>" with every failed check named and split
by "; ". It doesn't echo receipt values or script lines, so
the verdict can't leak a model name or a sha.

Receipt checks (the key names are OPENED; a real receipt
has no model or window key, and this tool doesn't look for
one):
  - f4_applied is the JSON boolean true, not "true" or 1
  - f4_base_sha and f4_new_sha are present, non-empty
    strings, and they don't match each other
  - t4k_applied is the JSON boolean false; a missing key
    can't confirm false, so it rejects

Script checks (the real shapes are OPENED via doc 39, not
opened directly here; no real canary script was read for
this version, so extraction from a real script is UNTESTED):
  - Model: the model line starts with the pattern
    "REPO, FILE = " after optional leading whitespace, as in
    the doc 39 shape REPO, FILE = 'unsloth/<model>-GGUF',
    '<model>-UD-Q4_K_M.gguf' on line 7. The line number
    isn't checked; the pattern is. The whole line is
    compared between the v9 and v8 scripts, with only
    trailing whitespace stripped. Leading and inner
    whitespace must match exactly, and so must the value.
    This is a sameness check, not a shape validation: if
    both scripts carry the same odd value after the pattern,
    they pass this check. The only shape demand is a
    non-empty value after the pattern.
  - Window: the context window is the token "-c 65536"
    inside the long server-launch string around line 92
    (OPENED via doc 39). It's found with a regex built on
    -c\\s+(\\d+) and the number is compared between scripts
    as an integer, so spacing around it doesn't matter.
  - Fail-closed: each script must yield exactly one model
    line and exactly one window value. Missing is a reject,
    and so is ambiguous: two model lines reject even if
    they're identical, and two window matches reject even
    if they carry the same number, because this tool can't
    tell which one the server actually used. v2 guessed at
    MODEL and window-word assignment lines and found none in
    the real scripts; v3 doesn't guess at other spellings.
    A script that sets the model or window some other way
    rejects rather than waves the run through.

Window regex hardening, and its limits: the pattern is
(?<![\\w-])-c\\s+(\\d+)(?![\\w.]). The lookbehind means the
-c must stand alone, so a longer flag ending in c, a
combined short-flag cluster, or a double-dash flag doesn't
count. The lookahead means the digits can't run into a
word character or a decimal point, so a longer token isn't
truncated into a window value. What it can't do is tell a
real window token from some other tool's standalone -c
flag with a numeric argument, or from a -c token inside a
comment. If a script carries both, that's two matches and
it rejects as ambiguous, which is the safe direction. The
residual risk is a script with no real window token but
one unrelated -c number in each version: both would be
compared as if they were the window and could pass. There's
no way to rule that out from doc 39 alone, because the
launch string's other contents are NOT OPENED here, so this
tool doesn't invent a context anchor. Two more spellings
reject as missing rather than pass: "-c65536" with no
space, and "-c=65536". If a real script ever uses one, the
fix is a format fact, not a looser guess.

An input that can't be read, a receipt that isn't JSON, or
a receipt that isn't a JSON object rejects with that reason.

Exit codes: 0 = PROCEED, 1 = REJECT (a check failed),
2 = REJECT (an input couldn't be read as needed).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_MODEL_LINE = re.compile(r"^\s*REPO, FILE = (\S.*)$")
_WINDOW = re.compile(r"(?<![\w-])-c\s+(\d+)(?![\w.])")


def extract_model_lines(text):
    """Whole model lines, trailing whitespace stripped.

    A model line starts with the doc 39 pattern after
    optional leading whitespace and carries a non-empty
    value. The line is kept exactly as written otherwise,
    leading whitespace included, so the comparison is of
    the whole line.
    """
    lines = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if _MODEL_LINE.match(line):
            lines.append(line)
    return lines


def extract_window_values(text):
    """Every standalone -c number in the text, as ints.

    More than one match is ambiguous and the caller rejects;
    this function doesn't pick a favourite.
    """
    return [int(value) for value in _WINDOW.findall(text)]


def _script_reasons(label, model_lines, window_values):
    reasons = []
    if not model_lines:
        reasons.append(
            f"{label} canary script has no model line")
    elif len(model_lines) > 1:
        reasons.append(
            f"{label} canary script has multiple model lines")
    if not window_values:
        reasons.append(
            f"{label} canary script has no window value")
    elif len(window_values) > 1:
        reasons.append(
            f"{label} canary script has multiple window values")
    return reasons


def check(receipt, v9_text, v8_text):
    """List of failure reasons; empty means proceed."""
    reasons = []
    if receipt.get("f4_applied") is not True:
        reasons.append("f4_applied is not true")
    base_sha = receipt.get("f4_base_sha")
    new_sha = receipt.get("f4_new_sha")
    if not (isinstance(base_sha, str) and base_sha.strip()) \
            or not (isinstance(new_sha, str) and new_sha.strip()):
        reasons.append("f4_base_sha or f4_new_sha is missing")
    elif base_sha.strip() == new_sha.strip():
        reasons.append("f4_base_sha equals f4_new_sha")
    if receipt.get("t4k_applied") is not False:
        reasons.append("t4k_applied is not false")

    v9_model = extract_model_lines(v9_text)
    v8_model = extract_model_lines(v8_text)
    v9_window = extract_window_values(v9_text)
    v8_window = extract_window_values(v8_text)
    reasons.extend(_script_reasons("v9", v9_model, v9_window))
    reasons.extend(_script_reasons("v8", v8_model, v8_window))
    if len(v9_model) == 1 and len(v8_model) == 1 \
            and v9_model[0] != v8_model[0]:
        reasons.append(
            "model lines differ between v9 and v8 "
            "canary scripts")
    if len(v9_window) == 1 and len(v8_window) == 1 \
            and v9_window[0] != v8_window[0]:
        reasons.append(
            "window values differ between v9 and v8 "
            "canary scripts")
    return reasons


def _load_receipt(path):
    """Receipt dict, or None if it can't be read as an object."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _load_text(path):
    """File text, or None if it can't be read."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="One verdict line: PROCEED, or REJECT "
                    "with every failed check named.")
    parser.add_argument("receipt", help="v9 canary receipt JSON")
    parser.add_argument("v9_canary", help="v9 canary script")
    parser.add_argument("v8_canary", help="v8 canary script")
    args = parser.parse_args(argv)

    receipt = _load_receipt(args.receipt)
    v9_text = _load_text(args.v9_canary)
    v8_text = _load_text(args.v8_canary)
    unreadable = []
    if receipt is None:
        unreadable.append(
            "receipt is unreadable or not a JSON object")
    if v9_text is None:
        unreadable.append("v9 canary script is unreadable")
    if v8_text is None:
        unreadable.append("v8 canary script is unreadable")
    if unreadable:
        print("REJECT: " + "; ".join(unreadable))
        return 2

    reasons = check(receipt, v9_text, v8_text)
    if reasons:
        print("REJECT: " + "; ".join(reasons))
        return 1
    print("PROCEED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
