#!/usr/bin/env python3
"""Flip counts from exact repeats, plus a wobble model for totals.

Usage:
    python3 run_variance_report.py --example
    python3 run_variance_report.py --vector 100001 --vector 000001
    python3 run_variance_report.py \
        --group first=100001,000001 --group second=100001,100001

A pass vector is one run over the tasks in a fixed order: 1 for
vault pass, 0 for did not pass, so 100001 means T1 and T6 passed
out of six. Commas and spaces inside a vector are ignored. Every
vector in one call must have the same length, and that length is
n. A group is a set of exact repeats of one configuration; bare
--vector flags form a single group. Group names are labels the
caller picks and they are printed back, so don't put anything
private in them.

A flip is one task changing verdict between two consecutive
repeats in the order given. Per-task flip counts are summed over
groups, and the flip rate is total flips over total task-pairs
(one pair is one task across one consecutive repeat boundary).
A group with a single repeat contributes no pairs and is flagged;
if no group has a repeat, there is nothing to estimate and the
tool exits 2 rather than printing a made-up zero.

The simulation is a model of wobble, not a measurement. It takes
each observed run in turn as a baseline, flips each of the n
tasks independently with probability equal to the estimated flip
rate, and records the pass total of the simulated repeat. The
report gives the spread of those totals and how often a repeat
total moves away from its own baseline. Three assumptions are
baked in and none of them is verified here: tasks flip
independently, every task shares one flip rate, and the estimated
rate is the true rate. The exact binomial interval printed for
the flip rate shows how shaky that last one is at this size, and
a flip rate of exactly 0 makes the model degenerate (every
simulated repeat equals its baseline), which means "no flips
seen yet", not "no wobble exists". Heterogeneous tasks break the
shared-rate assumption in a specific way: a task that always
passes and a task that never passes both look stable, while the
model spreads their flip chance over all n tasks.

--n sets the task count for the simulation when it differs from
the vector length. Baseline pass counts are then scaled by
n / vector length and rounded, and the report says so. The seed
is fixed by default so two calls with the same inputs print the
same numbers.

Worked example (--example), the four screening runs from doc 36
(OPENED, that doc's table): v5 and its exact repeat v8 passed
T1,T6 then T6 only, so 100001 then 000001, one flip. v6 and its
exact repeat v7 passed T1,T6 both times, so 100001 twice, no
flips. Pooled flip rate 1/12. At n=6 that is screening: signals,
not evidence, and one flip in twelve task-pairs can't pin a rate.

Exit codes: 0 = report printed, 2 = bad input (no vectors, a
vector with characters other than 0/1, mismatched lengths, no
repeat pairs to estimate a flip rate from, or a non-positive
--sims or --n).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys

EXAMPLE_GROUPS = [
    ("v5/v8", ["100001", "000001"]),
    ("v6/v7", ["100001", "100001"]),
]


def parse_vector(text):
    """One pass vector as a list of 0/1 ints."""
    cleaned = text.replace(",", "").replace(" ", "").strip()
    if not cleaned or any(ch not in "01" for ch in cleaned):
        raise ValueError(
            "a pass vector is 0/1 characters only, e.g. 100001")
    return [int(ch) for ch in cleaned]


def parse_groups(vector_args, group_args):
    """[(name, [vector, ...]), ...] from CLI arguments."""
    groups = []
    if vector_args:
        groups.append(("repeats",
                       [parse_vector(v) for v in vector_args]))
    for item in group_args or []:
        name, sep, rest = item.partition("=")
        if not sep or not name.strip() or not rest.strip():
            raise ValueError(
                "--group looks like name=100001,000001")
        groups.append((name.strip(),
                       [parse_vector(v) for v in rest.split(",")
                        if v.strip()]))
    if not groups:
        raise ValueError(
            "no pass vectors given; pass --vector, --group, "
            "or --example")
    lengths = {len(vector) for _name, vectors in groups
               for vector in vectors}
    if len(lengths) != 1:
        raise ValueError(
            "every vector must cover the same number of tasks; "
            f"got lengths {sorted(lengths)}")
    return groups


def flip_counts(groups):
    """Per-task flips, total flips, and total task-pairs."""
    n = len(groups[0][1][0])
    per_task = [0] * n
    pairs = 0
    for _name, vectors in groups:
        for earlier, later in zip(vectors, vectors[1:]):
            pairs += n
            for index in range(n):
                if earlier[index] != later[index]:
                    per_task[index] += 1
    return per_task, sum(per_task), pairs


def _binom_cdf(k, n, p):
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i)
               for i in range(k + 1))


def _bisect(fn, target, increasing):
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if (fn(mid) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k, n, alpha=0.05):
    """Exact two-sided interval for a binomial rate."""
    if n <= 0:
        raise ValueError("denominator must be positive")
    if not 0 <= k <= n:
        raise ValueError("count must sit inside 0..denominator")
    half = alpha / 2
    low = 0.0 if k == 0 else _bisect(
        lambda p: 1 - _binom_cdf(k - 1, n, p), half, True)
    high = 1.0 if k == n else _bisect(
        lambda p: _binom_cdf(k, n, p), half, False)
    return low, high


def simulate(groups, flip_rate, sims, seed, n=None):
    """Spread of simulated repeat pass totals.

    Each observed run is a baseline in turn. A simulated repeat
    flips each task independently with probability flip_rate, so
    its total is baseline passes kept plus baseline fails flipped
    up. Returns totals, per-simulation moves from baseline, and
    the baselines used. The caller labels this a model.
    """
    if sims <= 0:
        raise ValueError("--sims must be positive")
    vector_len = len(groups[0][1][0])
    if n is None:
        n = vector_len
    if n <= 0:
        raise ValueError("--n must be positive")
    baselines = []
    for _name, vectors in groups:
        for vector in vectors:
            passes = sum(vector)
            if n != vector_len:
                passes = round(passes * n / vector_len)
            baselines.append(passes)
    rng = random.Random(seed)
    totals = []
    moves = []
    for index in range(sims):
        baseline = baselines[index % len(baselines)]
        kept = sum(1 for _ in range(baseline)
                   if rng.random() >= flip_rate)
        gained = sum(1 for _ in range(n - baseline)
                     if rng.random() < flip_rate)
        total = kept + gained
        totals.append(total)
        moves.append(total - baseline)
    return {"n": n, "baselines": baselines, "totals": totals,
            "moves": moves, "scaled": n != vector_len}


def _quantile(sorted_values, fraction):
    if not sorted_values:
        raise ValueError("no values")
    position = fraction * (len(sorted_values) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return float(sorted_values[low])
    return (sorted_values[low] * (high - position)
            + sorted_values[high] * (position - low))


def summarize(groups, sims=20000, seed=0, n=None):
    """The report as a dict. Raises ValueError on bad input."""
    per_task, flips, pairs = flip_counts(groups)
    if pairs == 0:
        raise ValueError(
            "no repeat pairs: every group has a single run, so "
            "a flip rate can't be estimated")
    flip_rate = flips / pairs
    low, high = clopper_pearson(flips, pairs)
    sim = simulate(groups, flip_rate, sims, seed, n)
    totals = sorted(sim["totals"])
    mean = sum(totals) / len(totals)
    variance = sum((t - mean) ** 2 for t in totals) / len(totals)
    histogram = {}
    for total in totals:
        histogram[total] = histogram.get(total, 0) + 1
    moves = sim["moves"]
    return {
        "n_tasks": len(groups[0][1][0]),
        "groups": [{"name": name,
                    "vectors": ["".join(map(str, v))
                                for v in vectors],
                    "totals": [sum(v) for v in vectors]}
                   for name, vectors in groups],
        "single_run_groups": [name for name, vectors in groups
                              if len(vectors) < 2],
        "per_task_flips": {f"T{i + 1}": count
                           for i, count in enumerate(per_task)},
        "flips": flips,
        "task_pairs": pairs,
        "flip_rate": flip_rate,
        "flip_rate_interval_95": [low, high],
        "simulation": {
            "label": "model of wobble, not a measurement",
            "sims": sims,
            "seed": seed,
            "n": sim["n"],
            "baselines": sim["baselines"],
            "baselines_scaled": sim["scaled"],
            "mean_total": mean,
            "sd_total": math.sqrt(variance),
            "quantiles": {
                "p05": _quantile(totals, 0.05),
                "p25": _quantile(totals, 0.25),
                "p50": _quantile(totals, 0.50),
                "p75": _quantile(totals, 0.75),
                "p95": _quantile(totals, 0.95),
            },
            "histogram": {str(k): histogram[k]
                          for k in sorted(histogram)},
            "prob_total_moves": sum(1 for m in moves if m) / sims,
            "prob_move_at_least_2":
                sum(1 for m in moves if abs(m) >= 2) / sims,
        },
    }


def format_report(report):
    sim = report["simulation"]
    lines = ["Screening only: signals, not evidence."]
    for group in report["groups"]:
        vectors = ", ".join(group["vectors"])
        totals = ", ".join(str(t) for t in group["totals"])
        lines.append(f"group {group['name']}: {vectors} "
                     f"(pass totals {totals})")
    if report["single_run_groups"]:
        lines.append("flag: group(s) with a single run "
                     "contribute no flip pairs: "
                     + ", ".join(report["single_run_groups"]))
    flips = ", ".join(f"{task}={count}" for task, count
                      in report["per_task_flips"].items())
    lines.append(f"per-task flips: {flips}")
    low, high = report["flip_rate_interval_95"]
    lines.append(
        f"flip rate: {report['flips']}/{report['task_pairs']} "
        f"task-pairs = {report['flip_rate']:.3f} "
        f"(exact 95% interval {low:.3f} to {high:.3f}; "
        "the interval treats task-pairs as independent, "
        "and they aren't, so it understates the uncertainty)")
    lines.append(
        f"simulation ({sim['label']}): {sim['sims']} seeded "
        f"repeats (seed {sim['seed']}) at n={sim['n']}, "
        f"baselines {sim['baselines']}"
        + (" scaled from the vector length"
           if sim["baselines_scaled"] else ""))
    if report["flip_rate"] == 0:
        lines.append("flag: flip rate is 0, so the model is "
                     "degenerate and every simulated repeat "
                     "equals its baseline; that means no flips "
                     "seen yet, not no wobble")
    quantiles = sim["quantiles"]
    lines.append(
        f"simulated pass total: mean {sim['mean_total']:.2f}, "
        f"sd {sim['sd_total']:.2f}, p05 {quantiles['p05']:.1f}, "
        f"p25 {quantiles['p25']:.1f}, p50 {quantiles['p50']:.1f}, "
        f"p75 {quantiles['p75']:.1f}, p95 {quantiles['p95']:.1f}")
    histogram = ", ".join(f"{total}:{count}" for total, count
                          in sim["histogram"].items())
    lines.append(f"simulated totals histogram: {histogram}")
    lines.append(
        f"P(repeat total differs from its baseline) = "
        f"{sim['prob_total_moves']:.1%}; "
        f"P(moves by 2 or more) = "
        f"{sim['prob_move_at_least_2']:.1%}")
    lines.append("Model assumptions, all UNTESTED here: tasks "
                 "flip independently, one shared flip rate, and "
                 "the estimated rate is the true rate.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Per-task flip counts from exact repeats "
                    "and a seeded model of pass-total wobble. "
                    "Screening only: signals, not evidence.")
    parser.add_argument("--vector", action="append", default=[],
                        help="one run as 0/1 per task, repeatable; "
                             "bare vectors form one group")
    parser.add_argument("--group", action="append", default=[],
                        help="name=vec,vec for one repeat group, "
                             "repeatable")
    parser.add_argument("--example", action="store_true",
                        help="run the doc 36 v5/v8 and v6/v7 "
                             "worked example")
    parser.add_argument("--sims", type=int, default=20000,
                        help="simulated repeats (default 20000)")
    parser.add_argument("--seed", type=int, default=0,
                        help="simulation seed (default 0)")
    parser.add_argument("--n", type=int, default=None,
                        help="task count for the simulation if "
                             "it differs from the vector length")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    try:
        if args.example:
            if args.vector or args.group:
                raise ValueError(
                    "--example doesn't combine with --vector "
                    "or --group")
            groups = [(name, [parse_vector(v) for v in vectors])
                      for name, vectors in EXAMPLE_GROUPS]
        else:
            groups = parse_groups(args.vector, args.group)
        report = summarize(groups, sims=args.sims,
                           seed=args.seed, n=args.n)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sys.stdout.write(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
