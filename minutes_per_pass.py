#!/usr/bin/env python3
"""Minutes per vault pass, per run.

Usage:
    python3 minutes_per_pass.py v5:43:2/6 v8:51:1/6
    python3 minutes_per_pass.py --example

Each argument is LABEL:MINUTES:PASSES or
LABEL:MINUTES:PASSES/TOTAL. The label is a run name (v5,
v8, ...), never a task name. Minutes can be fractional.
When a run has 0 vault passes the figure is "undefined",
not infinity and not the raw minutes: dividing by zero
passes doesn't give a cost per pass, it gives no passes,
and printing a number would invite comparisons the run
didn't earn.

Worked example (--example, from the queue 12 table,
OPENED: doc 36): v5 took 43 minutes for 2/6 vault passes
(21.5 minutes per pass), v8 51 for 1/6 (51.0), v6 90 for
2/6 (45.0), v7 75 for 2/6 (37.5). Read those as screening
signals only. At n=6 one more or fewer vault pass moves a
run's figure by a third or more, so the gap between 21.5
and 51.0 is mostly one task flipping, not a measured
efficiency difference. Every run of this tool prints that
note; it isn't optional decoration.

A pooled line (all minutes over all vault passes) prints
when more than one run is given. Pooling exact repeats of
one arm is defensible; pooling different arms mixes what
the runs were testing, and the tool can't tell which
you're doing, so the pooled line is labeled and the
per-run lines stay primary.

Exit codes: 0 = table printed
Exit codes: 2 = bad input (malformed spec, negative minutes, passes over total)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import sys

NOTE = ("note: per-pass figures at n=6 swing hard; one more "
        "or fewer vault pass moves them by a lot, so treat "
        "gaps as screening signals, not evidence.")
EXAMPLE = [("v5", 43.0, 2, 6), ("v8", 51.0, 1, 6),
           ("v6", 90.0, 2, 6), ("v7", 75.0, 2, 6)]


def parse_spec(spec):
    """(label, minutes, passes, total-or-None) or ValueError."""
    parts = spec.split(":")
    if len(parts) != 3 or not parts[0].strip():
        raise ValueError(
            f"{spec!r} isn't LABEL:MINUTES:PASSES[/TOTAL]")
    label = parts[0].strip()
    try:
        minutes = float(parts[1])
    except ValueError:
        raise ValueError(f"{spec!r}: minutes isn't a number")
    if minutes < 0:
        raise ValueError(f"{spec!r}: minutes can't be negative")
    counts = parts[2].split("/")
    if len(counts) > 2:
        raise ValueError(f"{spec!r}: passes isn't PASSES[/TOTAL]")
    try:
        passes = int(counts[0])
        total = int(counts[1]) if len(counts) == 2 else None
    except ValueError:
        raise ValueError(f"{spec!r}: passes/total aren't integers")
    if passes < 0 or (total is not None and total <= 0):
        raise ValueError(f"{spec!r}: counts must be positive")
    if total is not None and passes > total:
        raise ValueError(f"{spec!r}: passes exceed total")
    return label, minutes, passes, total


def minutes_per_pass(minutes, passes):
    """Float, or None when passes is 0 (undefined)."""
    if passes == 0:
        return None
    return minutes / passes


def _fmt(value):
    return "undefined" if value is None else f"{value:.1f}"


def format_table(runs):
    lines = []
    for label, minutes, passes, total in runs:
        count = f"{passes}/{total}" if total is not None \
            else str(passes)
        lines.append(
            f"{label}: {minutes:g} min, {count} vault pass, "
            f"{_fmt(minutes_per_pass(minutes, passes))} "
            "min per vault pass")
    if len(runs) > 1:
        total_minutes = sum(r[1] for r in runs)
        total_passes = sum(r[2] for r in runs)
        lines.append(
            f"pooled: {total_minutes:g} min, {total_passes} "
            f"vault pass, "
            f"{_fmt(minutes_per_pass(total_minutes, total_passes))} "
            "min per vault pass (pooling different arms mixes "
            "what they tested; per-run lines are primary)")
    lines.append(NOTE)
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Minutes per vault pass per run, "
                    "\"undefined\" at 0 passes.")
    parser.add_argument("runs", nargs="*",
                        metavar="LABEL:MINUTES:PASSES[/TOTAL]",
                        help="one run per argument")
    parser.add_argument("--example", action="store_true",
                        help="print the queue 12 worked example "
                             "(v5, v8, v6, v7)")
    args = parser.parse_args(argv)
    if args.example:
        if args.runs:
            print("error: --example takes no run arguments",
                  file=sys.stderr)
            return 2
        sys.stdout.write(format_table(EXAMPLE))
        return 0
    if not args.runs:
        print("error: give at least one run, or --example",
              file=sys.stderr)
        return 2
    try:
        runs = [parse_spec(spec) for spec in args.runs]
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(format_table(runs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
