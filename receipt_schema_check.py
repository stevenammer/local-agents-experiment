#!/usr/bin/env python3
"""Check a receipt's top-level keys against the known list.

Usage:
    python3 receipt_schema_check.py RECEIPT
        [--kind v5|v9] [--allow-extra]

The key lists are OPENED. The v5 receipt has 13 top-level
keys; v9 adds f4_applied, f4_base_sha, and f4_new_sha, for
16 in all. The default kind is v9, since that's the current
receipt; pass --kind v5 for an older one. A real receipt
file is NOT OPENED here, so this is UNTESTED against one.

It prints three lines:
    missing: <sorted keys, split by ", ", or "none">
    unknown: <sorted keys, split by ", ", or "none">
    OK        (or DRIFT)

Only key presence is checked. Types and values aren't
checked at all, and values aren't echoed, so a receipt
with the right keys and nonsense values still gets OK.
That's deliberate: this tool catches a drifting format
early, it doesn't vouch for the contents. Unknown key
names are printed, since naming them is the point.

--allow-extra still lists unknown keys but doesn't call
them drift, for a receipt that's expected to grow new keys
before the list here catches up. Missing keys are always
drift, even with --allow-extra.

Exit codes: 0 = OK, 1 = DRIFT, 2 = bad input (a receipt
that can't be read, isn't JSON, or isn't a JSON object).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

V5_KEYS = frozenset({
    "steps",
    "passed",
    "prebuilt_tag",
    "prebuilt_libcuda_dirs",
    "prebuilt_probe",
    "build_mode",
    "vram_after_load",
    "preflight_tail",
    "t4k_applied",
    "mini_swe_agent_version",
    "input_listing",
    "total_min",
    "server_log_tail",
})
V9_KEYS = V5_KEYS | {
    "f4_applied",
    "f4_base_sha",
    "f4_new_sha",
}
KEYS_BY_KIND = {"v5": V5_KEYS, "v9": V9_KEYS}


def check(receipt, kind):
    """Return (missing, unknown) as sorted lists of keys."""
    expected = KEYS_BY_KIND[kind]
    present = set(receipt)
    return sorted(expected - present), sorted(present - expected)


def _load_receipt(path):
    """Receipt dict, or None if it can't be read as an object."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="List missing and unknown receipt keys, "
                    "then print OK or DRIFT.")
    parser.add_argument("receipt", help="receipt JSON")
    parser.add_argument("--kind", choices=("v5", "v9"),
                        default="v9",
                        help="receipt kind (default: %(default)s)")
    parser.add_argument("--allow-extra", action="store_true",
                        help="list unknown keys without "
                             "calling them drift")
    args = parser.parse_args(argv)

    receipt = _load_receipt(args.receipt)
    if receipt is None:
        print("ERROR: receipt is unreadable or not a "
              "JSON object")
        return 2

    missing, unknown = check(receipt, args.kind)
    print("missing: " + (", ".join(missing) if missing
                         else "none"))
    print("unknown: " + (", ".join(unknown) if unknown
                         else "none"))
    drift = bool(missing) or (bool(unknown)
                              and not args.allow_extra)
    print("DRIFT" if drift else "OK")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
