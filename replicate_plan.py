#!/usr/bin/env python3
"""What replicates buy you on a fixed set of tasks, and what they don't.

Usage:
    python3 replicate_plan.py
    python3 replicate_plan.py --tasks 6 --max-replicates 5
    python3 replicate_plan.py --alpha 0.05

The setup: one arm is run R times (R replicates) on each of T tasks,
6 tasks by default, R from 1 to 5. The temptation is to pool the runs
and treat T x R task-replicate pairs as if they were T x R separate
tasks, then feed the discordant pairs to a sign test (the exact
discordant-pair test power_table.py uses). This tool prints that
pooled number next to the honest task-level number so the gap is
visible instead of hidden.

The pairing unit is the task. Replicates of the same task share the
task text, the hidden tests, and whatever makes that task easy or
hard, so they aren't independent tasks and they don't add task
diversity. What they do add is information about run-to-run
randomness on these tasks: a better estimate of each task's pass
probability, and a way to see which tasks are flaky (mixed outcomes
across replicates) instead of stable passes or stable failures.

Two readings of "discordant pairs" come up with replicates, and
neither one says what a pooled table seems to say:

1. Same arm against itself. Compare replicate batch 1 with batch 2
   on the same tasks. A discordant pair is a task that flipped. The
   count of flips measures instability. The direction of the flips
   (which batch happened to pass) is mostly order, not skill, because
   it's the same arm both times. A 6 to 0 flip split would point at
   something changing between batches (settings, seed, environment),
   not at one batch being a better arm.

2. Two arms, each replicated. Pairing replicate i of arm A with
   replicate i of arm K is arbitrary unless the replicates are
   matched by seed or conditions. When both arms have mixed outcomes
   on a task, the discordant count depends on how you match the
   replicates up, so the pooled b and c aren't well defined. The
   defensible unit stays the task: compare per-task pass rates, and
   remember there are only T of them.

So the table shows, for each R: runs per arm, the smallest net
discordant difference the pooled sign test could call significant
(the naive number), and the smallest task-level difference that can
reach alpha (the honest number for claims about tasks in general).
The pooled number shrinks as a share of runs as R grows, but the
task-level number doesn't move, because T doesn't move. If your
claim is only about these exact tasks, averaged over run randomness,
replicates genuinely help and a per-task pass-rate comparison is
the right tool. If your claim is about tasks like these, 6 tasks is
the bottleneck and no R fixes it.

Replicates also can't fix a margin or equivalence claim at task
level: showing two arms are within a small margin on tasks in
general needs enough tasks, not more reruns of the same ones.

Standalone note: sign_p_value and smallest_detectable are vendored
below from night-queue6/out/power_table.py (same definitions,
including the strict p < alpha rule) so this file runs on its own
from this directory. If power_table.py changes its definitions,
this copy won't follow it automatically.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import math
import sys

DEFAULT_TASKS = 6
DEFAULT_MAX_REPLICATES = 5
DEFAULT_ALPHA = 0.05


def _check_int(value, name, minimum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer: {value!r}")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}: {value!r}")
    return value


# --- Vendored from night-queue6/out/power_table.py -------------------
# Copied so this tool is standalone in its own directory. Keep the
# definitions in sync by hand if the original changes.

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

# --- End of vendored helpers -----------------------------------------


def exact_sign_p_value(b, c):
    """Two-sided sign test p-value for an observed b/c split.

    Unlike sign_p_value, which is the floor when every discordant
    pair agrees, this is the p-value for the split you actually
    saw: twice the chance of a split at least as lopsided under a
    fair coin, capped at 1.
    """
    _check_int(b, "b", 0)
    _check_int(c, "c", 0)
    discordant = b + c
    if discordant == 0:
        return 1.0
    tail = sum(math.comb(discordant, i)
               for i in range(min(b, c) + 1)) / 2 ** discordant
    return min(1.0, 2.0 * tail)


def same_arm_discordance(first, second):
    """Flips between two replicate batches of the same arm.

    first and second are pass/fail sequences (truthy means pass),
    one entry per task, in the same task order. b counts tasks the
    first batch passed and the second failed, c the reverse. The
    discordant total is the instability signal; the p-value only
    asks whether the flips lean one way, which for the same arm
    would suggest something changed between batches rather than
    one batch being better.
    """
    first = list(first)
    second = list(second)
    if len(first) != len(second):
        raise ValueError(
            f"batch lengths differ: {len(first)} vs {len(second)}")
    if not first:
        raise ValueError("batches must cover at least one task")
    b = sum(1 for x, y in zip(first, second) if x and not y)
    c = sum(1 for x, y in zip(first, second) if y and not x)
    return {
        "tasks": len(first),
        "b": b,
        "c": c,
        "discordant": b + c,
        "flip_share": (b + c) / len(first),
        "p_value_two_sided": exact_sign_p_value(b, c),
    }


def mixed_outcome_tasks(pass_counts, replicates):
    """How many tasks are flaky: neither always pass nor always fail.

    pass_counts holds one pass count per task, each between 0 and
    replicates. A task with a mixed count is one where the outcome
    depends on the run, which is exactly what a single replicate
    can't show you.
    """
    _check_int(replicates, "replicates", 1)
    counts = list(pass_counts)
    if not counts:
        raise ValueError("pass_counts must cover at least one task")
    for count in counts:
        _check_int(count, "pass count", 0)
        if count > replicates:
            raise ValueError(
                f"pass count {count} exceeds replicates {replicates}")
    mixed = sum(1 for count in counts if 0 < count < replicates)
    return {
        "tasks": len(counts),
        "replicates": replicates,
        "mixed": mixed,
        "mixed_share": mixed / len(counts),
        "always_pass": sum(1 for count in counts
                           if count == replicates),
        "always_fail": sum(1 for count in counts if count == 0),
    }


def replicate_row(replicates, tasks=DEFAULT_TASKS,
                  alpha=DEFAULT_ALPHA):
    """One table row: R replicates over T tasks.

    The pooled columns treat every task-replicate pair as its own
    paired unit, which is the naive reading. The task-level columns
    keep the task as the unit, which is the reading that supports
    claims about tasks beyond these T. max_se_per_task is the
    standard error of one task's pass-rate estimate in the worst
    case (true pass probability 0.5), assuming replicates are
    independent given the task; shared seeds or settings would make
    the real error larger.
    """
    _check_int(replicates, "replicates", 1)
    _check_int(tasks, "tasks", 1)
    pooled_pairs = tasks * replicates
    naive_two = smallest_detectable(pooled_pairs, alpha, "two-sided")
    naive_one = smallest_detectable(pooled_pairs, alpha, "greater")
    task_two = smallest_detectable(tasks, alpha, "two-sided")
    task_one = smallest_detectable(tasks, alpha, "greater")
    return {
        "replicates": replicates,
        "tasks": tasks,
        "runs_per_arm": pooled_pairs,
        "pooled_pairs": pooled_pairs,
        "naive_detectable_two_sided": naive_two["difference"],
        "naive_share_two_sided": naive_two["share"],
        "naive_detectable_one_sided": naive_one["difference"],
        "task_units": tasks,
        "task_detectable_two_sided": task_two["difference"],
        "task_share_two_sided": task_two["share"],
        "task_detectable_one_sided": task_one["difference"],
        "per_task_granularity": 1.0 / replicates,
        "max_se_per_task": math.sqrt(0.25 / replicates),
    }


def replicate_table(tasks=DEFAULT_TASKS,
                    max_replicates=DEFAULT_MAX_REPLICATES,
                    alpha=DEFAULT_ALPHA):
    """Rows for R = 1..max_replicates over the same T tasks."""
    _check_int(max_replicates, "max_replicates", 1)
    return [replicate_row(r, tasks, alpha)
            for r in range(1, max_replicates + 1)]


def _fmt_difference(difference, share):
    if difference is None:
        return "none"
    return f"{difference} ({share:.0%})"


def format_table(rows):
    lines = [
        "R   runs/arm  pooled pairs  naive detectable   "
        "task units  task-level detectable  per-task step  "
        "max SE/task",
    ]
    for row in rows:
        naive = _fmt_difference(row["naive_detectable_two_sided"],
                                row["naive_share_two_sided"])
        task_level = _fmt_difference(
            row["task_detectable_two_sided"],
            row["task_share_two_sided"])
        lines.append(
            f"{row['replicates']:<4}{row['runs_per_arm']:<10}"
            f"{row['pooled_pairs']:<14}{naive:<19}"
            f"{row['task_units']:<12}{task_level:<23}"
            f"{row['per_task_granularity']:<15.3f}"
            f"{row['max_se_per_task']:.3f}")
    return "\n".join(lines)


def format_report(tasks=DEFAULT_TASKS,
                  max_replicates=DEFAULT_MAX_REPLICATES,
                  alpha=DEFAULT_ALPHA):
    rows = replicate_table(tasks, max_replicates, alpha)
    lines = [
        f"Replicates of the same arm over {tasks} tasks, "
        f"alpha {alpha:g} (two-sided sign test, p < alpha)",
        "",
        format_table(rows),
        "",
        "How to read this:",
        "- The pairing unit is the task, so the task-level column "
        "is the one that supports claims about tasks in general. "
        "It doesn't improve as R grows, because the task count "
        "doesn't grow.",
        "- The naive column pools task-replicate pairs as if they "
        "were independent tasks. Replicates of one task share that "
        "task's difficulty, so they aren't independent, and the "
        "naive share flatters the evidence. Don't quote it as a "
        "task-level result.",
        "- What R does buy: a per-task pass rate in steps of "
        "1/R instead of pass/fail, a smaller standard error on "
        "each task's pass probability (max SE column, worst case "
        "at a 50% pass chance, and only if replicates are "
        "independent given the task), and sight of flaky tasks "
        "that flip between replicates.",
        "- Same arm against itself: discordant pairs are flips. "
        "Their count measures instability; their direction mostly "
        "measures batch order, not skill.",
        "- Two arms, each replicated: pairing replicate i of one "
        "arm with replicate i of the other is arbitrary unless "
        "replicates are matched by seed or conditions, so pooled "
        "discordant counts aren't well defined when outcomes are "
        "mixed. Compare per-task pass rates instead.",
        "- Replicates can't show the arms are within a small "
        "margin on tasks in general, and can't fix task selection. "
        "That takes more tasks, not more reruns.",
    ]
    if rows and rows[0]["task_detectable_two_sided"] is None:
        lines.append(
            f"- With only {tasks} tasks, even every task going "
            f"one way can't reach alpha {alpha:g} two-sided, so "
            f"no task-level difference is detectable at all here.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="What N replicates over a fixed task set can "
                    "and can't show with a discordant-pair test.")
    parser.add_argument("--tasks", type=int, default=DEFAULT_TASKS,
                        help="number of distinct tasks "
                             "(default 6)")
    parser.add_argument("--max-replicates", type=int,
                        default=DEFAULT_MAX_REPLICATES,
                        help="largest replicate count in the table "
                             "(default 5)")
    parser.add_argument("--alpha", type=float, default=DEFAULT_ALPHA,
                        help="sign test alpha (default 0.05)")
    args = parser.parse_args(argv)
    try:
        print(format_report(args.tasks, args.max_replicates,
                            args.alpha))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
