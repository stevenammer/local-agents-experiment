#!/usr/bin/env python3
"""Poll `kaggle kernels status <slug>` until the kernel stops.

Usage:
    python3 kaggle_poller.py USER/KERNEL-SLUG [--interval 30]
        [--max-wait 14400]

Prints exactly one line to stdout when polling stops, for example:

    user/my-kernel COMPLETE polls=12 elapsed=330s

Exit code is 0 only for COMPLETE. It is 1 for ERROR,
CANCEL_ACKNOWLEDGED, TIMEOUT (still non-terminal at --max-wait),
UNKNOWN (unrecognized status text through --max-wait), and
CLI_ERROR (the status command kept failing). Bad arguments exit 2
through argparse. Nothing is printed while polling, so the one
line is safe to capture in a script. Progress, if wanted, belongs
to the caller.

Status handling: RUNNING, QUEUED, and CANCEL_REQUESTED are
non-terminal. COMPLETE, ERROR, and CANCEL_ACKNOWLEDGED are
terminal. Anything else is unknown: polling continues until
--max-wait, then the raw text is reported (flattened to one line)
instead of guessing. The status token is extracted from anywhere
in the output and a prefix such as "KernelWorkerStatus." is
stripped, because the exact stdout format is UNVERIFIED: the
queue 7 KAGGLE_API_CHEATSHEET.md found no status enumeration on
the opened official docs, so these strings come from the brief,
not from verified docs. Check the raw line against one real run
before trusting this in an unattended batch.

The runner is injectable for tests. A runner takes the argv list
and returns (returncode, stdout, stderr); returning just a stdout
string also works and means returncode 0. The default runner
shells out to the kaggle CLI. A failing status command is retried
because a transient API error should not kill a long wait, but
MAX_CONSECUTIVE_FAILURES failures in a row stop the poll as
CLI_ERROR so a bad slug or missing auth does not burn the whole
max-wait. A successful call resets the failure count.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time

TERMINAL = ("COMPLETE", "ERROR", "CANCEL_ACKNOWLEDGED")
NON_TERMINAL = ("RUNNING", "QUEUED", "CANCEL_REQUESTED")
KNOWN = TERMINAL + NON_TERMINAL
MAX_CONSECUTIVE_FAILURES = 3

# Longest first so CANCEL_ACKNOWLEDGED wins over any shorter token
# that could match inside it.
_TOKEN_RE = re.compile(
    r"(?<![A-Z_])(" + "|".join(sorted(KNOWN, key=len, reverse=True))
    + r")(?![A-Z_])")


def parse_status(text):
    """Status token from CLI output, or None if unrecognized.

    Case-insensitive. The last known token in the text wins, so a
    line like "KernelWorkerStatus.COMPLETE" parses, and any
    chatter before the real status does not.
    """
    if not text:
        return None
    matches = _TOKEN_RE.findall(text.upper())
    return matches[-1] if matches else None


def default_runner(argv):
    """Run the kaggle CLI. Returns (returncode, stdout, stderr)."""
    done = subprocess.run(argv, capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def _flatten(text, limit=200):
    """One printable line from arbitrary CLI output."""
    flat = " ".join(str(text).split())
    return flat[:limit - 3] + "..." if len(flat) > limit else flat


def poll(slug, runner=default_runner, interval=30.0, max_wait=14400.0,
         sleep=time.sleep, clock=time.monotonic):
    """Poll until terminal, timeout, or repeated CLI failure.

    Returns a dict: slug, status (a terminal status, TIMEOUT,
    UNKNOWN, or CLI_ERROR), last_status (last recognized status or
    None), raw (last raw output, flattened), polls, elapsed.
    sleep and clock are injectable so tests never wait.
    """
    if interval <= 0:
        raise ValueError("interval must be positive")
    if max_wait < 0:
        raise ValueError("max_wait must not be negative")
    argv = ["kaggle", "kernels", "status", slug]
    start = clock()
    polls = 0
    failures = 0
    last_status = None
    raw = ""
    while True:
        polls += 1
        try:
            result = runner(argv)
            if isinstance(result, str):
                returncode, stdout, stderr = 0, result, ""
            else:
                returncode, stdout, stderr = result
        except OSError as error:
            returncode, stdout, stderr = 1, "", str(error)
        raw = _flatten(stdout or stderr)
        if returncode != 0:
            failures += 1
            if failures >= MAX_CONSECUTIVE_FAILURES:
                return {"slug": slug, "status": "CLI_ERROR",
                        "last_status": last_status, "raw": raw,
                        "polls": polls, "elapsed": clock() - start}
        else:
            failures = 0
            status = parse_status(stdout)
            if status is not None:
                last_status = status
                if status in TERMINAL:
                    return {"slug": slug, "status": status,
                            "last_status": status, "raw": raw,
                            "polls": polls,
                            "elapsed": clock() - start}
        elapsed = clock() - start
        if elapsed >= max_wait:
            # Recognized but still going is TIMEOUT. Never
            # recognized at all is UNKNOWN, which is the louder
            # signal that the CLI output shape changed.
            final = "TIMEOUT" if last_status else "UNKNOWN"
            return {"slug": slug, "status": final,
                    "last_status": last_status, "raw": raw,
                    "polls": polls, "elapsed": elapsed}
        sleep(min(interval, max_wait - elapsed))


def format_result(result):
    """The single stdout line for a finished poll."""
    line = (f"{result['slug']} {result['status']} "
            f"polls={result['polls']} "
            f"elapsed={result['elapsed']:.0f}s")
    if result["status"] == "TIMEOUT" and result["last_status"]:
        line += f" last={result['last_status']}"
    if result["status"] in ("UNKNOWN", "CLI_ERROR") and result["raw"]:
        line += f" raw={result['raw']!r}"
    return line


def main(argv=None, runner=default_runner, sleep=time.sleep,
         clock=time.monotonic):
    parser = argparse.ArgumentParser(
        description="Poll kaggle kernels status until the kernel "
                    "stops. Prints one line. Exit 0 only for "
                    "COMPLETE.")
    parser.add_argument("slug", help="kernel slug, USER/KERNEL-SLUG")
    parser.add_argument("--interval", type=float, default=30.0,
                        help="seconds between polls (default 30)")
    parser.add_argument("--max-wait", type=float, default=14400.0,
                        help="give up after this many seconds "
                             "(default 14400, four hours)")
    args = parser.parse_args(argv)
    if args.interval <= 0 or args.max_wait < 0:
        parser.error("--interval must be positive and --max-wait "
                     "must not be negative")
    result = poll(args.slug, runner=runner, interval=args.interval,
                  max_wait=args.max_wait, sleep=sleep, clock=clock)
    print(format_result(result))
    return 0 if result["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())
