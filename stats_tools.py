#!/usr/bin/env python3
"""Exact small-sample statistics for paired task comparisons.

Run the tests with: python3 -m unittest test_stats_tools -v

Built for comparing two agents on the same small set of tasks, where
normal approximations lie. Everything here is exact enumeration or a
seeded bootstrap, standard library only, no network, no subprocess.

- mcnemar_exact(b, c): exact McNemar test on discordant pairs. b is
  the count of pairs where the first agent passes and the second
  fails, c is the opposite. Concordant pairs carry no information
  about which agent is better, so they do not enter. Under the null,
  b is Binomial(b + c, 0.5).
- sign_test(positive, negative): the same exact binomial machinery
  for paired differences, ties dropped by the caller.
- clopper_pearson(k, n): exact binomial confidence interval for a
  pass rate, found by bisecting the binomial tail probabilities.
- paired_bootstrap_ci(differences, seed=...): percentile bootstrap
  interval for a mean paired difference.
- paired_bootstrap_ratio_ci(pairs, seed=...): percentile bootstrap
  interval for a difference in tokens per accepted change, resampling
  whole tasks so the pairing survives. Each pair is
  (a_tokens, a_accepted, b_tokens, b_accepted) for one task.
- smallest_detectable_difference_table(): for N = 5, 8, 14 paired
  tasks at 80 percent power, the smallest pass-rate difference the
  exact McNemar test can detect, plus the smallest standardized
  paired mean difference from the normal formula. The McNemar column
  needs an assumed discordant-pair rate; the default 1.0 (every pair
  discordant) is the most optimistic case, so real detectable
  differences are larger. At N = 5 the exact two-sided test cannot
  reject at alpha 0.05 at all, and the table says None instead of
  inventing a number.

Python 3.10, standard library only.
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist

ALTERNATIVES = ("two-sided", "greater", "less")


def _check_count(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer: {value!r}")
    return value


def _check_probability(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number in (0, 1): {value!r}")
    if not math.isfinite(value) or not 0 < value < 1:
        raise ValueError(f"{name} must be in (0, 1): {value!r}")
    return float(value)


def binom_pmf(k, n, p=0.5):
    """P(X = k) for X ~ Binomial(n, p), exact via math.comb."""
    _check_count(k, "k")
    _check_count(n, "n")
    if k > n:
        return 0.0
    return math.comb(n, k) * p ** k * (1 - p) ** (n - k)


def binom_cdf(k, n, p=0.5):
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(binom_pmf(i, n, p) for i in range(k + 1))


def _exact_binomial_p(successes, trials, alternative):
    if alternative not in ALTERNATIVES:
        raise ValueError(
            f"alternative must be one of {ALTERNATIVES}: {alternative!r}")
    if trials == 0:
        return 1.0
    lower = binom_cdf(successes, trials)          # P(X <= successes)
    upper = 1.0 - binom_cdf(successes - 1, trials)  # P(X >= successes)
    if alternative == "greater":
        return min(1.0, upper)
    if alternative == "less":
        return min(1.0, lower)
    return min(1.0, 2.0 * min(lower, upper))


def mcnemar_exact(b, c, alternative="two-sided"):
    """Exact McNemar test on discordant pairs.

    b: pairs where the first agent passes and the second fails.
    c: pairs where the first fails and the second passes.
    alternative "greater" tests whether the first agent wins more
    discordant pairs than chance, "less" the opposite.
    """
    _check_count(b, "b")
    _check_count(c, "c")
    return {
        "b": b,
        "c": c,
        "discordant": b + c,
        "alternative": alternative,
        "p_value": _exact_binomial_p(b, b + c, alternative),
    }


def sign_test(positive, negative, alternative="two-sided"):
    """Exact sign test: positive vs negative paired differences.

    Ties are excluded before calling, so positive + negative is the
    number of pairs that moved at all. Same exact binomial null as
    McNemar, which is why the two agree on the same counts.
    """
    _check_count(positive, "positive")
    _check_count(negative, "negative")
    return {
        "positive": positive,
        "negative": negative,
        "n": positive + negative,
        "alternative": alternative,
        "p_value": _exact_binomial_p(positive, positive + negative,
                                     alternative),
    }


def clopper_pearson(k, n, confidence=0.95):
    """Exact (Clopper-Pearson) interval for a binomial pass rate.

    The lower bound is the p where P(X >= k) = alpha / 2 and the
    upper bound is the p where P(X <= k) = alpha / 2, each found by
    bisection on the exact binomial tails. k = 0 gives lower 0 and
    k = n gives upper 1, by definition of the method.
    """
    _check_count(k, "k")
    _check_count(n, "n")
    if n == 0 or k > n:
        raise ValueError(f"need 0 <= k <= n and n > 0: k={k!r} n={n!r}")
    confidence = _check_probability(confidence, "confidence")
    half_alpha = (1.0 - confidence) / 2.0

    def bisect(tail, target):
        # tail(p) is monotone; 200 halvings is far past float noise.
        lo, hi = 0.0, 1.0
        increasing = tail(0.0) < tail(1.0)
        for _ in range(200):
            mid = (lo + hi) / 2.0
            if (tail(mid) < target) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    lower = 0.0 if k == 0 else bisect(
        lambda p: 1.0 - binom_cdf(k - 1, n, p), half_alpha)
    upper = 1.0 if k == n else bisect(
        lambda p: binom_cdf(k, n, p), half_alpha)
    return {
        "k": k,
        "n": n,
        "rate": k / n,
        "confidence": confidence,
        "lower": lower,
        "upper": upper,
    }


def _percentile(sorted_values, q):
    """Linear-interpolation percentile of an already sorted list."""
    if not sorted_values:
        raise ValueError("percentile of an empty list")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = q * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[int(rank)]
    return (sorted_values[low] * (high - rank)
            + sorted_values[high] * (rank - low))


def _bootstrap_interval(estimates, confidence):
    estimates.sort()
    half_alpha = (1.0 - confidence) / 2.0
    return (_percentile(estimates, half_alpha),
            _percentile(estimates, 1.0 - half_alpha))


def paired_bootstrap_ci(differences, seed, resamples=10000,
                        confidence=0.95):
    """Percentile bootstrap interval for a mean paired difference.

    differences holds one number per paired task, for example tokens
    for agent A minus tokens for agent B on that task. The seed is a
    required argument so a reported interval can be reproduced
    exactly. Resampling is over tasks, keeping each pair intact.
    """
    values = [float(d) for d in differences]
    if not values:
        raise ValueError("differences must not be empty")
    if any(not math.isfinite(d) for d in values):
        raise ValueError("differences must all be finite numbers")
    _check_count(resamples, "resamples")
    if resamples == 0:
        raise ValueError("resamples must be positive")
    confidence = _check_probability(confidence, "confidence")
    rng = random.Random(seed)
    n = len(values)
    estimates = []
    for _ in range(resamples):
        total = sum(values[rng.randrange(n)] for _ in range(n))
        estimates.append(total / n)
    lower, upper = _bootstrap_interval(estimates, confidence)
    return {
        "estimate": sum(values) / n,
        "lower": lower,
        "upper": upper,
        "confidence": confidence,
        "n": n,
        "resamples": resamples,
        "seed": seed,
    }


def _tokens_per_accepted(pairs, offset):
    tokens = sum(pair[offset] for pair in pairs)
    accepted = sum(pair[offset + 1] for pair in pairs)
    if accepted == 0:
        return None
    return tokens / accepted


def paired_bootstrap_ratio_ci(pairs, seed, resamples=10000,
                              confidence=0.95):
    """Bootstrap interval for a difference in tokens per accepted change.

    Each pair is (a_tokens, a_accepted, b_tokens, b_accepted) for one
    task run by both agents. The statistic is total A tokens over
    total A accepted, minus the same for B, so a task that produced
    no accepted change still counts its tokens. Whole tasks are
    resampled. A resample where either agent accepted nothing has no
    defined ratio; those resamples are skipped and counted in
    skipped_resamples, so a large count warns that the interval
    rests on thin data. If every resample is skipped, or the full
    data has an agent with zero accepted, that is a ValueError.
    """
    rows = []
    for pair in pairs:
        if len(pair) != 4:
            raise ValueError(
                "each pair must be (a_tokens, a_accepted, "
                f"b_tokens, b_accepted): {pair!r}")
        row = tuple(float(v) for v in pair)
        if any(not math.isfinite(v) or v < 0 for v in row):
            raise ValueError(f"pair values must be finite and not negative: {pair!r}")
        rows.append(row)
    if not rows:
        raise ValueError("pairs must not be empty")
    _check_count(resamples, "resamples")
    if resamples == 0:
        raise ValueError("resamples must be positive")
    confidence = _check_probability(confidence, "confidence")

    def statistic(sample):
        a = _tokens_per_accepted(sample, 0)
        b = _tokens_per_accepted(sample, 2)
        if a is None or b is None:
            return None
        return a - b

    estimate = statistic(rows)
    if estimate is None:
        raise ValueError(
            "tokens per accepted change is undefined: an agent "
            "accepted nothing in the full data")
    rng = random.Random(seed)
    n = len(rows)
    estimates = []
    skipped = 0
    for _ in range(resamples):
        sample = [rows[rng.randrange(n)] for _ in range(n)]
        value = statistic(sample)
        if value is None:
            skipped += 1
        else:
            estimates.append(value)
    if not estimates:
        raise ValueError("every bootstrap resample had an agent with "
                         "zero accepted changes")
    lower, upper = _bootstrap_interval(estimates, confidence)
    return {
        "estimate": estimate,
        "lower": lower,
        "upper": upper,
        "confidence": confidence,
        "n": n,
        "resamples": resamples,
        "skipped_resamples": skipped,
        "seed": seed,
    }


def _mcnemar_power(n, discordant_rate, win_probability, alpha):
    """Exact power of the two-sided McNemar test.

    Discordant count M ~ Binomial(n, discordant_rate); given M = m,
    wins B ~ Binomial(m, win_probability). Power is the total
    probability of outcomes whose exact two-sided p-value is at most
    alpha, summed over every (m, b) outcome. No approximation.
    """
    power = 0.0
    for m in range(n + 1):
        p_m = binom_pmf(m, n, discordant_rate)
        if p_m == 0.0:
            continue
        for b in range(m + 1):
            if _exact_binomial_p(b, m, "two-sided") <= alpha:
                power += p_m * binom_pmf(b, m, win_probability)
    return power


def smallest_detectable_difference(n, alpha=0.05, power=0.80,
                                   discordant_rate=1.0):
    """Smallest pass-rate difference detectable with n paired tasks.

    The pass-rate difference is discordant_rate * (2q - 1), where q
    is the chance the better agent wins a discordant pair. q is
    scanned upward from 0.5 in steps of 0.001 and the first q whose
    exact McNemar power reaches the target wins, so the answer is
    good to about 0.002 in the difference. Returns None when even
    q = 1 cannot reach the target power, which happens at n = 5 for
    alpha 0.05: a 5-0 split has two-sided p = 0.0625.
    """
    _check_count(n, "n")
    if n == 0:
        raise ValueError("n must be positive")
    alpha = _check_probability(alpha, "alpha")
    power = _check_probability(power, "power")
    if isinstance(discordant_rate, bool) or not isinstance(
            discordant_rate, (int, float)) \
            or not math.isfinite(discordant_rate) \
            or not 0 < discordant_rate <= 1:
        raise ValueError(
            f"discordant_rate must be in (0, 1]: {discordant_rate!r}")
    for step in range(501):
        q = 0.5 + step * 0.001
        if _mcnemar_power(n, discordant_rate, q, alpha) >= power:
            return discordant_rate * (2.0 * q - 1.0)
    return None


def smallest_detectable_difference_table(ns=(5, 8, 14), alpha=0.05,
                                         power=0.80,
                                         discordant_rate=1.0):
    """Detectable-difference table for paired task counts.

    Each row carries the exact McNemar detectable pass-rate
    difference under the stated discordant_rate assumption (1.0 is
    the optimistic every-pair-discordant case), and the standardized
    paired mean difference dz from the normal formula
    (z_{1 - alpha/2} + z_{power}) / sqrt(n), for continuous paired
    outcomes such as tokens. The dz column is a normal approximation
    and is labeled as one; at these sizes it is optimistic too.
    """
    alpha = _check_probability(alpha, "alpha")
    power = _check_probability(power, "power")
    z = NormalDist().inv_cdf(1.0 - alpha / 2.0) + NormalDist().inv_cdf(power)
    rows = []
    for n in ns:
        _check_count(n, "n")
        if n == 0:
            raise ValueError("n must be positive")
        rows.append({
            "n": n,
            "alpha": alpha,
            "power": power,
            "discordant_rate": discordant_rate,
            "mcnemar_detectable_difference":
                smallest_detectable_difference(
                    n, alpha=alpha, power=power,
                    discordant_rate=discordant_rate),
            "paired_mean_dz_normal_approx": z / math.sqrt(n),
        })
    return rows
