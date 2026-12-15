#!/usr/bin/env python3
"""Summarize per-run vault pass counts with an exact interval.

Usage:
    python3 replicate_stats.py 1,1,3,2 --out-of 6
    python3 replicate_stats.py 1 1 3 2 --out-of 6

Each count is one run's vault pass count out of the same number
of tasks (--out-of, default 6). It prints the mean count per run,
the range across runs, and the pooled rate with an exact binomial
95% interval (Clopper-Pearson). The interval is found by bisection
on the binomial CDF, so it doesn't need anything beyond the
standard library.

This is screening, and the output says so: signals, not evidence.
Pooling also treats every task-run as an independent trial, and
that isn't true when the same tasks repeat across runs, so the
interval is narrower than the real uncertainty. Don't quote it as
if the runs were independent samples.

Zero runs and a zero denominator don't get a made-up answer: both
are bad input and exit 2 with the reason on stderr. A count above
the denominator, or a negative count, is bad input too.

Exit codes: 0 = summary printed, 2 = bad input (no runs, a zero
or negative denominator, or a count outside 0..denominator).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import math
import sys


def _binom_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i)
               for i in range(k + 1))


def _bisect(fn, target, increasing):
    """Find p in [0, 1] where fn(p) crosses target."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if (fn(mid) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k, n, alpha=0.05):
    """Exact two-sided interval for a binomial rate.

    Returns (low, high). At the edges it doesn't invent width on
    the impossible side: k = 0 gives low 0.0 and k = n gives
    high 1.0.
    """
    if n <= 0:
        raise ValueError("denominator must be positive")
    if not 0 <= k <= n:
        raise ValueError("count must sit inside 0..denominator")
    half = alpha / 2
    if k == 0:
        low = 0.0
    else:
        # P(X >= k | p) rises with p; solve P(X >= k) = alpha/2.
        low = _bisect(lambda p: 1 - _binom_cdf(k - 1, n, p),
                      half, increasing=True)
    if k == n:
        high = 1.0
    else:
        # P(X <= k | p) falls with p; solve P(X <= k) = alpha/2.
        high = _bisect(lambda p: _binom_cdf(k, n, p),
                       half, increasing=False)
    return low, high


def parse_counts(items):
    """Counts from CLI items, each one int or a comma list."""
    counts = []
    for item in items:
        for piece in item.split(","):
            piece = piece.strip()
            if piece:
                counts.append(int(piece))
    return counts


def summarize(counts, out_of):
    """The summary as text. Raises ValueError on bad input."""
    if out_of <= 0:
        raise ValueError(
            f"--out-of is {out_of}, so there's no rate to compute; "
            "it has to be at least 1")
    if not counts:
        raise ValueError(
            "no runs given, so there's nothing to summarize; "
            "pass at least one per-run count")
    for count in counts:
        if not 0 <= count <= out_of:
            raise ValueError(
                f"count {count} sits outside 0..{out_of}, so it "
                "can't be a vault pass count out of "
                f"{out_of} tasks")
    runs = len(counts)
    pooled_k = sum(counts)
    pooled_n = runs * out_of
    mean = pooled_k / runs
    low, high = clopper_pearson(pooled_k, pooled_n)
    lines = [
        "Screening only: signals, not evidence.",
        f"runs: {runs} (counts {', '.join(map(str, counts))} "
        f"out of {out_of} tasks each)",
        f"mean vault pass per run: {mean:.2f} of {out_of} "
        f"({mean / out_of:.1%})",
        f"range across runs: {min(counts)} to {max(counts)}",
        f"pooled: {pooled_k}/{pooled_n} = {pooled_k / pooled_n:.1%}",
        f"exact binomial 95% interval (Clopper-Pearson) for the "
        f"pooled rate: {low:.1%} to {high:.1%}",
        "Pooling treats each task-run as independent, and repeated "
        "tasks aren't, so the interval understates the uncertainty.",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Mean, range, and exact binomial 95% interval "
                    "for per-run vault pass counts. Screening "
                    "only: signals, not evidence.")
    parser.add_argument("counts", nargs="*",
                        help="per-run counts, comma separated or "
                             "space separated, e.g. 1,1,3,2")
    parser.add_argument("--out-of", type=int, default=6,
                        help="tasks per run (default 6)")
    args = parser.parse_args(argv)
    try:
        counts = parse_counts(args.counts)
    except ValueError:
        print("error: counts have to be whole numbers, e.g. "
              "1,1,3,2", file=sys.stderr)
        return 2
    try:
        print(summarize(counts, args.out_of))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
