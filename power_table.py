#!/usr/bin/env python3
"""How much disagreement a small paired run can afford, and detect.

Usage:
    python3 power_table.py
    python3 power_table.py --n 14
    python3 power_table.py --n 14 --n 6 --margin 2 --alpha 0.05

The win rule lets the local arm K sit within a margin of 2 passes
below the reference arm A: k >= a - 2, where a and k are the pass
counts on N paired tasks. A discordant pair is a task one arm
passes and the other fails. Write b for tasks A passes and K
fails, and c for tasks K passes and A fails. Then a - k = b - c,
so the margin is b - c <= 2. Discordant pairs that go K's way
offset pairs that go A's way, which is why the total number of
discordant pairs K can afford depends on the split, not just on
the total. For each arm-A pass count a this prints:

- k_min: the fewest passes K can have and still meet the margin.
- one-way losses afforded: the largest b with c = 0 that still
  meets the margin. This is the number to use when every
  disagreement goes against K.
- max discordant: the largest b + c that still meets the margin,
  with the split that reaches it and the k it leaves. A large
  number here means heavy churn can hide behind a passing margin,
  not that K is close to A task by task. When a is low the max is
  reached by K passing many tasks A failed, which meets the
  margin by going above A rather than by matching it; the k at
  max column shows when that is happening.

The smallest detectable difference is the smallest net pass
difference, |a - k| = |b - c|, whose exact sign test p-value can
reach alpha. It is reached only in the best case, when every
discordant pair goes the same way, so it also equals the fewest
discordant pairs that can reach alpha at all. Both the two-sided
p-value and the one-sided p-value in the winning arm's favour are
given, because the report template uses the one-sided form and
most readers expect the two-sided one. Alpha defaults to 0.05.
No threshold was preregistered for the sealed run, so treat alpha
as a reading aid, not a decision rule.

At N = 14 the margin of 2 is far below the smallest detectable
difference of 6 two-sided (5 one-sided), so a run this size can
show the margin was met but cannot show the arms are equally good
or that a 2 task gap is real. At N = 6 only a 6 to 0 discordant
sweep reaches two-sided alpha 0.05 at all.

Counts are found by enumerating every feasible (b, c) split. N is
small, so enumeration is clearer than a closed form and cannot
drift from the definitions above.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import math
import sys

DEFAULT_NS = (14, 6)
DEFAULT_MARGIN = 2
DEFAULT_ALPHA = 0.05


def _check_int(value, name, minimum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer: {value!r}")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}: {value!r}")
    return value


def feasible_splits(n, a):
    """Every (b, c) split that can occur when A passes a of n.

    b counts tasks A passes and K fails, so b <= a. c counts tasks
    K passes and A fails, so c <= n - a. Those two bounds are the
    whole constraint; k then falls out as a - b + c.
    """
    _check_int(n, "n", 1)
    _check_int(a, "a", 0)
    if a > n:
        raise ValueError(f"a must be at most n: a={a!r}, n={n!r}")
    return [(b, c) for b in range(a + 1)
            for c in range(n - a + 1)]


def row_for(n, a, margin=DEFAULT_MARGIN):
    """What K can afford at this a, under k >= a - margin."""
    _check_int(margin, "margin", 0)
    splits = feasible_splits(n, a)
    within = [(b, c) for b, c in splits if b - c <= margin]
    # Largest discordant total; ties go to the split with the
    # largest b, the one closest to breaking the margin.
    b, c = max(within, key=lambda split: (split[0] + split[1],
                                          split[0]))
    return {
        "n": n,
        "a": a,
        "margin": margin,
        "k_min": max(0, a - margin),
        "one_way_losses": max(b for b, c in within if c == 0),
        "max_discordant": b + c,
        "max_split_b": b,
        "max_split_c": c,
        "k_at_max_discordant": a - b + c,
    }


def power_table(n, margin=DEFAULT_MARGIN):
    """One row per arm-A pass count a in 0..n."""
    _check_int(n, "n", 1)
    return [row_for(n, a, margin) for a in range(n + 1)]


def sign_p_value(discordant, alternative="two-sided"):
    """Exact sign test p-value when all discordant pairs agree.

    With d discordant pairs all going one way, the one-sided
    p-value is (1/2)^d and the two-sided one is twice that,
    capped at 1. Any split of the same d pairs gives a larger
    p-value, so this is the floor for that d.
    """
    _check_int(discordant, "discordant", 0)
    if alternative == "greater":
        return 0.5 ** discordant
    if alternative == "two-sided":
        return min(1.0, 2.0 * 0.5 ** discordant)
    raise ValueError(
        f"alternative must be 'two-sided' or 'greater': "
        f"{alternative!r}")


def smallest_detectable(n, alpha=DEFAULT_ALPHA,
                        alternative="two-sided"):
    """Smallest net pass difference that can reach alpha at size n.

    Returns a dict with the difference in tasks and as a share of
    n, the p-value at that difference, or None values when even a
    clean sweep of all n discordant pairs cannot reach alpha.
    """
    _check_int(n, "n", 1)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)):
        raise ValueError(f"alpha must be a number: {alpha!r}")
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError(f"alpha must be between 0 and 1: {alpha!r}")
    for difference in range(n + 1):
        p_value = sign_p_value(difference, alternative)
        if p_value < alpha:
            return {
                "n": n,
                "alpha": alpha,
                "alternative": alternative,
                "difference": difference,
                "share": difference / n,
                "p_value": p_value,
            }
    return {
        "n": n,
        "alpha": alpha,
        "alternative": alternative,
        "difference": None,
        "share": None,
        "p_value": sign_p_value(n, alternative),
    }


def format_table(rows):
    lines = [
        "a   k_min  one-way losses  max discordant  split b/c  "
        "k at max",
    ]
    for row in rows:
        lines.append(
            f"{row['a']:<4}{row['k_min']:<7}"
            f"{row['one_way_losses']:<16}"
            f"{row['max_discordant']:<16}"
            f"{row['max_split_b']}/{row['max_split_c']:<9}"
            f"{row['k_at_max_discordant']}")
    return "\n".join(lines)


def format_detectable(result, margin=DEFAULT_MARGIN):
    label = ("two-sided" if result["alternative"] == "two-sided"
             else "one-sided")
    if result["difference"] is None:
        return (
            f"smallest detectable difference ({label}, alpha "
            f"{result['alpha']:g}): none. Even all {result['n']} "
            f"discordant pairs going one way gives p = "
            f"{result['p_value']:.6g}, which does not reach "
            f"alpha.")
    return (
        f"smallest detectable difference ({label}, alpha "
        f"{result['alpha']:g}): {result['difference']} tasks "
        f"({result['share']:.1%} of {result['n']}), reached only "
        f"when at least {result['difference']} discordant pairs "
        f"all go the same way, p = {result['p_value']:.6g}. "
        f"The margin of {margin} is "
        f"{'below' if margin < result['difference'] else 'at or above'} "
        f"that, so meeting the margin does not by itself show "
        f"the arms are equally good.")


def format_report(ns=DEFAULT_NS, margin=DEFAULT_MARGIN,
                  alpha=DEFAULT_ALPHA):
    blocks = []
    for n in ns:
        lines = [
            f"N = {n}, margin = {margin} (K passes at least "
            f"a - {margin})",
            format_table(power_table(n, margin)),
            format_detectable(
                smallest_detectable(n, alpha, "two-sided"), margin),
            format_detectable(
                smallest_detectable(n, alpha, "greater"), margin),
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Discordant pairs the local arm can afford "
                    "within the margin, and the smallest "
                    "detectable pass difference, per run size.")
    parser.add_argument("--n", type=int, action="append",
                        dest="ns",
                        help="run size; repeat for several "
                             "(default: 14 and 6)")
    parser.add_argument("--margin", type=int,
                        default=DEFAULT_MARGIN,
                        help="passes K may sit below A "
                             "(default 2)")
    parser.add_argument("--alpha", type=float,
                        default=DEFAULT_ALPHA,
                        help="sign test alpha for the smallest "
                             "detectable difference (default "
                             "0.05)")
    args = parser.parse_args(argv)
    try:
        print(format_report(args.ns or DEFAULT_NS, args.margin,
                            args.alpha))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
