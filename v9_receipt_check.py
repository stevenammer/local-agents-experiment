#!/usr/bin/env python3
"""Gate a v9 canary receipt against the v5 receipt.

Usage:
    python3 v9_receipt_check.py v9_receipt.json v5_receipt.json

Prints exactly one verdict line: "PROCEED", or
"REJECT: <reason>" with every failed check named, separated
by "; ". Checks, all of which must hold to proceed:

  - f4_applied is true in the v9 receipt (the JSON boolean,
    not the string "true" and not 1)
  - f4_base_sha and f4_new_sha are present, non-empty strings,
    and differ from each other
  - t4k_applied is false in the v9 receipt (the JSON boolean;
    a missing field cannot confirm false, so it rejects)
  - the model name matches the v5 receipt
  - the window matches the v5 receipt

Field names for the model and window in a real receipt are
NOT OPENED here, so this tool looks for the spellings below,
at the top level or one level down in a nested object, and
rejects if it cannot find them rather than guessing. That
alias list is UNTESTED against a real capture; if a real
receipt spells these differently, the fix is to add the
spelling here, not to wave the run through.

  model:  model, model_name, model_id
  window: window, context_window, window_tokens,
          context_length, max_model_len, max_context

Model names compare exactly after trimming whitespace (case
matters). Windows compare as whole numbers; a digit string
("32768") and the number 32768 are the same window. Receipt
values (model name, shas) are never echoed in the verdict, so
the line is safe to paste anywhere.

A receipt that is unreadable, not JSON, or not a JSON object
is a REJECT with that reason, still one line.

Exit codes: 0 = PROCEED, 1 = REJECT (a check failed),
2 = REJECT (a receipt could not be read as a JSON object).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MODEL_KEYS = ("model", "model_name", "model_id")
WINDOW_KEYS = ("window", "context_window", "window_tokens",
               "context_length", "max_model_len", "max_context")
MISSING = object()


def _find(receipt, keys):
    """First value for any of keys, top level then nested."""
    for key in keys:
        if key in receipt:
            return receipt[key]
    for value in receipt.values():
        if isinstance(value, dict):
            for key in keys:
                if key in value:
                    return value[key]
    return MISSING


def _window_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def check(v9, v5):
    """List of failure reasons; empty means proceed."""
    reasons = []
    if v9.get("f4_applied") is not True:
        reasons.append("f4_applied is not true")
    base_sha = v9.get("f4_base_sha")
    new_sha = v9.get("f4_new_sha")
    if not (isinstance(base_sha, str) and base_sha.strip()) \
            or not (isinstance(new_sha, str) and new_sha.strip()):
        reasons.append("f4_base_sha or f4_new_sha is missing")
    elif base_sha.strip() == new_sha.strip():
        reasons.append("f4_base_sha equals f4_new_sha")
    if v9.get("t4k_applied") is not False:
        reasons.append("t4k_applied is not false")
    v9_model, v5_model = _find(v9, MODEL_KEYS), _find(v5, MODEL_KEYS)
    if v9_model is MISSING or v5_model is MISSING \
            or not isinstance(v9_model, str) \
            or not isinstance(v5_model, str) \
            or not v9_model.strip() or not v5_model.strip():
        reasons.append("model name missing from a receipt")
    elif v9_model.strip() != v5_model.strip():
        reasons.append("model name differs from the v5 receipt")
    v9_window = _window_number(_find(v9, WINDOW_KEYS))
    v5_window = _window_number(_find(v5, WINDOW_KEYS))
    if v9_window is None or v5_window is None:
        reasons.append("window missing or not a whole number "
                       "in a receipt")
    elif v9_window != v5_window:
        reasons.append("window differs from the v5 receipt")
    return reasons


def _load(path):
    """Receipt dict, or None if unreadable / not an object."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="One verdict line: PROCEED, or REJECT "
                    "with every failed receipt check named.")
    parser.add_argument("v9_receipt", help="v9 canary receipt JSON")
    parser.add_argument("v5_receipt", help="v5 receipt JSON")
    args = parser.parse_args(argv)
    v9 = _load(args.v9_receipt)
    v5 = _load(args.v5_receipt)
    if v9 is None or v5 is None:
        which = "v9" if v9 is None else "v5"
        print(f"REJECT: {which} receipt is unreadable or not "
              "a JSON object")
        return 2
    reasons = check(v9, v5)
    if reasons:
        print("REJECT: " + "; ".join(reasons))
        return 1
    print("PROCEED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
