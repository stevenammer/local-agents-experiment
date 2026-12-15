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
the denominator, or a negative count, is bad input too. Counts and
the denominator have to be whole numbers: bools, floats, and text
are bad input, not quietly rounded or counted as 1. Alpha has to
sit strictly between 0 and 1.

Exit codes: 0 = summary printed, 2 = bad input (no runs, a zero
or negative denominator, or a count outside 0..denominator).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import math
import re
import sys


def _binom_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p).

    Terms are summed in log space. The direct form builds huge
    exact integers with math.comb and overflows to float once n
    reaches the thousands, even though the probability itself is
    tame. Log space keeps big pooled counts working; terms far in
    the tail underflow to 0, which is fine at float precision.
    """
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p = math.log(p)
    log_q = math.log1p(-p)
    log_n_fact = math.lgamma(n + 1)
    terms = []
    for i in range(k + 1):
        log_term = (log_n_fact - math.lgamma(i + 1)
                    - math.lgamma(n - i + 1)
                    + i * log_p + (n - i) * log_q)
        terms.append(math.exp(log_term) if log_term > -745 else 0.0)
    return min(1.0, math.fsum(terms))


def _bisect(fn, target, increasing):
    """Find p in [0, 1] where fn(p) crosses target."""
    lo, hi = 0.0, 1.0
    for _ in range(100):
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
    if isinstance(k, bool) or not isinstance(k, int) \
            or isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("count and denominator must be whole numbers")
    if n <= 0:
        raise ValueError("denominator must be positive")
    if not 0 <= k <= n:
        raise ValueError("count must sit inside 0..denominator")
    if isinstance(alpha, bool) \
            or not isinstance(alpha, (int, float)) \
            or not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must sit strictly between 0 and 1")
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
    """Counts from CLI items, each one int or a comma list.

    Strict on purpose: int() alone also takes "1_0" (as 10),
    non-ASCII digits, and a leading plus, and the old loop
    silently dropped empty pieces, so "1,,2" read as two runs
    when the typist may have meant three. Only an optional minus
    and ASCII digits pass, and an empty piece is an error.
    """
    if isinstance(items, (str, bytes)):
        raise ValueError("counts must be a list of items, not text")
    counts = []
    for item in items:
        if not isinstance(item, str):
            raise ValueError("each count item must be text")
        for piece in item.split(","):
            piece = piece.strip()
            if not re.fullmatch(r"-?[0-9]+", piece):
                raise ValueError(
                    f"count {piece!r} isn't a whole number")
            counts.append(int(piece))
    return counts


def summarize(counts, out_of):
    """The summary as text. Raises ValueError on bad input."""
    if isinstance(out_of, bool) or not isinstance(out_of, int):
        raise ValueError("--out-of must be a whole number")
    if out_of <= 0:
        raise ValueError(
            f"--out-of is {out_of}, so there's no rate to compute; "
            "it has to be at least 1")
    if isinstance(counts, (str, bytes)):
        raise ValueError("counts must be a list of whole numbers, "
                         "not text")
    try:
        counts = list(counts)
    except TypeError:
        raise ValueError("counts must be a list of whole numbers") \
            from None
    if not counts:
        raise ValueError(
            "no runs given, so there's nothing to summarize; "
            "pass at least one per-run count")
    for count in counts:
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError(
                f"count {count!r} isn't a whole number, so it "
                "can't be a vault pass count")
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
    except ValueError as error:
        print(f"error: {error}; counts have to be whole "
              "numbers, e.g. 1,1,3,2", file=sys.stderr)
        return 2
    try:
        print(summarize(counts, args.out_of))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
