#!/usr/bin/env python3
"""Gate a v9 canary run from its receipt and two canary scripts.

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

Script checks (the real canary scripts are NOT OPENED, so
the extraction below is UNTESTED against them):
  - A model setting line is a line with an assignment "="
    (not "==") and a case-sensitive token that starts with
    MODEL, optionally followed by underscore parts in upper
    case or digits, as in MODEL = ... or MODEL_NAME = ...
  - A window setting line is a line with an assignment "="
    (not "==") and one of these tokens, optionally followed
    by underscore parts: WINDOW, window, CTX, ctx, CONTEXT,
    context, MAX_MODEL_LEN, max_model_len, CONTEXT_LENGTH,
    context_length, CONTEXT_WINDOW, context_window,
    WINDOW_TOKENS, or window_tokens. That list is exact;
    other spellings aren't guessed at, and a line that uses
    one won't be found, which rejects rather than waves the
    run through.
  - A line can count as both kinds, as in MODEL_WINDOW = ...
  - Lines compare as sets, so order and repeats don't
    matter. The only normalization is stripping trailing
    whitespace (including the newline); leading and inner
    whitespace must match exactly, and so must the value.
  - If either script hasn't got a model setting line or a
    window setting line, it rejects and names which script
    and which kind is missing. If the two model sets or the
    two window sets differ, it rejects.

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

_ASSIGN = re.compile(r"(?<![=!<>])=(?!=)")
_MODEL = re.compile(r"\bMODEL(?:_[A-Z0-9]+)*\b")
_WINDOW = re.compile(
    r"\b(?:WINDOW|window|CTX|ctx|CONTEXT|context"
    r"|MAX_MODEL_LEN|max_model_len"
    r"|CONTEXT_LENGTH|context_length"
    r"|CONTEXT_WINDOW|context_window"
    r"|WINDOW_TOKENS|window_tokens)"
    r"(?:_[A-Za-z0-9]+)*\b")


def extract_setting_lines(text):
    """Return (model lines, window lines) as sets of strings.

    Only assignment lines count. Trailing whitespace isn't
    kept; everything else is kept exactly as written.
    """
    model_lines = set()
    window_lines = set()
    for raw in text.splitlines():
        line = raw.rstrip()
        if not _ASSIGN.search(line):
            continue
        if _MODEL.search(line):
            model_lines.add(line)
        if _WINDOW.search(line):
            window_lines.add(line)
    return model_lines, window_lines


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

    v9_model, v9_window = extract_setting_lines(v9_text)
    v8_model, v8_window = extract_setting_lines(v8_text)
    for label, model_lines, window_lines in (
            ("v9", v9_model, v9_window),
            ("v8", v8_model, v8_window)):
        if not model_lines:
            reasons.append(
                f"{label} canary script has no model setting line")
        if not window_lines:
            reasons.append(
                f"{label} canary script has no window setting line")
    if v9_model and v8_model and v9_model != v8_model:
        reasons.append(
            "model setting lines differ between v9 and v8 "
            "canary scripts")
    if v9_window and v8_window and v9_window != v8_window:
        reasons.append(
            "window setting lines differ between v9 and v8 "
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
