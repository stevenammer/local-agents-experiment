#!/usr/bin/env python3
"""Win-rule table for a cheaper arm K against a reference arm A.

Run the tests with: python3 -m unittest test_winrule_table -v
Print the table with: python3 winrule_table.py --k-tokens 15000

The setup is 14 paired tasks. Arm A passes a of them and uses a mean
of a_tokens tokens per accepted change (39000 by default). Arm K is
the cheaper candidate: it passes k tasks and uses a mean of k_tokens
tokens per accepted change. K meets the win rule when both of these
hold:

- Pass rate: K passes no fewer than a - 2 tasks, so k >= a - 2.
- Tokens: K uses at most half of A's tokens per accepted change,
  so k_tokens <= a_tokens / 2.

winrule_table(k_tokens, a_tokens=39000) returns one cell for every
a in 8..14 and every k in a - 4..a. Each cell says whether the two
criteria hold, and it lists every discordant-pair split that could
produce those pass counts. A discordant pair is a task one arm
passes and the other fails: b counts tasks A passes and K fails, c
counts tasks A fails and K passes. The pass counts fix b - c = a - k
but they don't fix b and c on their own, because tasks both arms
pass or both fail don't show up in a or k separately. So a cell
lists each possible (b, c) pair, and for each pair the exact
one-sided sign-test p-value for the claim that A beats K on
discordant pairs: P(X >= b) for X ~ Binomial(b + c, 0.5). A small
p-value there is evidence K really is worse on passes, which is the
direction that would undercut a win. The smallest p-value any cell
in this table can show is 0.0625, at a - k = 4 with c = 0, so no
cell here can reach p < 0.05 on pass counts alone. That floor is a
fact about 14 tasks, not a bug in the table.

win_sentence(cell) states in one plain sentence what would have to
be true for the win rule to be met in that cell.

The exact binomial helpers below (binom_pmf, binom_cdf,
_exact_binomial_p, sign_test, _check_count) are copied from
stats_tools.py so this file stands on its own; they aren't imported,
so the table still works when only this file is copied. Their
behavior is unchanged from the source.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import math

TASKS = 14
DEFAULT_A_TOKENS = 39000
ALTERNATIVES = ("two-sided", "greater", "less")


# Copied from stats_tools.py, unchanged, so this file is
# self-contained. See the module docstring.
def _check_count(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer: {value!r}")
    return value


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


def sign_test(positive, negative, alternative="two-sided"):
    """Exact sign test: positive vs negative paired differences.

    Ties are excluded before calling, so positive + negative is the
    number of pairs that moved at all.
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
# End of the copied helpers.


def _check_pass_count(value, name):
    _check_count(value, name)
    if value > TASKS:
        raise ValueError(f"{name} must be at most {TASKS}: {value!r}")
    return value


def _check_tokens(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a positive number: {value!r}")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive number: {value!r}")
    return value


def discordant_possibilities(a, k):
    """Every (b, c) split that can produce pass counts a and k.

    b is the count of tasks A passes and K fails, c is the opposite.
    The counts force b - c = a - k. On top of that, c can't exceed
    the tasks A fails (14 - a) or the tasks K passes (k), and b
    can't exceed the tasks A passes (a) or the tasks K fails
    (14 - k); those last two bounds don't bite once the first two
    hold, but they're checked anyway so the reasoning stays visible.
    Each entry carries the discordant total and the exact one-sided
    sign-test p-value for A beating K, P(X >= b) with
    X ~ Binomial(b + c, 0.5).
    """
    _check_pass_count(a, "a")
    _check_pass_count(k, "k")
    rows = []
    for c in range(TASKS + 1):
        b = c + (a - k)
        if b < 0:
            continue
        if c > TASKS - a or c > k or b > a or b > TASKS - k:
            continue
        rows.append({
            "b": b,
            "c": c,
            "discordant": b + c,
            "p_value": sign_test(b, c, alternative="greater")["p_value"],
        })
    return rows


def winrule_cell(a, k, k_tokens, a_tokens=DEFAULT_A_TOKENS):
    """One cell of the table: pass counts a and k, token means given.

    The token criterion doesn't depend on a or k, only on the two
    token means, but it's reported in every cell so a cell can be
    read on its own.
    """
    _check_pass_count(a, "a")
    _check_pass_count(k, "k")
    _check_tokens(a_tokens, "a_tokens")
    _check_tokens(k_tokens, "k_tokens")
    pass_criterion = k >= a - 2
    token_criterion = k_tokens <= a_tokens / 2
    return {
        "a": a,
        "k": k,
        "tasks": TASKS,
        "a_tokens": a_tokens,
        "k_tokens": k_tokens,
        "token_limit": a_tokens / 2,
        "pass_criterion": pass_criterion,
        "token_criterion": token_criterion,
        "win": pass_criterion and token_criterion,
        "discordant": discordant_possibilities(a, k),
    }


def winrule_table(k_tokens, a_tokens=DEFAULT_A_TOKENS):
    """The full table: a in 8..14, and for each a, k in a - 4..a."""
    _check_tokens(a_tokens, "a_tokens")
    _check_tokens(k_tokens, "k_tokens")
    return [
        winrule_cell(a, k, k_tokens, a_tokens)
        for a in range(8, TASKS + 1)
        for k in range(a - 4, a + 1)
    ]


def _fmt_tokens(value):
    """Token counts without a trailing .0, so sentences stay clean."""
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def win_sentence(cell):
    """One plain sentence: what would have to be true for a win here.

    The pass counts and token means in the cell are taken as given,
    so the sentence names whichever criterion isn't met yet, or
    says both are met and the discordant split can't change that.
    """
    a, k = cell["a"], cell["k"]
    limit = _fmt_tokens(cell["token_limit"])
    if not cell["pass_criterion"] and not cell["token_criterion"]:
        return (
            f"K can't meet the win rule at {k} passes against A's {a} "
            f"unless it also passes at least {a - 2} of the {TASKS} "
            f"tasks and cuts its mean to at most {limit} tokens per "
            f"accepted change, half of A's {_fmt_tokens(cell['a_tokens'])}."
        )
    if not cell["pass_criterion"]:
        return (
            f"K's tokens are cheap enough, but at {k} passes against "
            f"A's {a} it would have to pass at least {a - 2} of the "
            f"{TASKS} tasks for the win rule to be met."
        )
    if not cell["token_criterion"]:
        return (
            f"K passes enough tasks at {k} against A's {a}, but the "
            f"win rule would only be met if its mean fell from "
            f"{_fmt_tokens(cell['k_tokens'])} to at most {limit} "
            f"tokens per accepted change, half of A's "
            f"{_fmt_tokens(cell['a_tokens'])}."
        )
    return (
        f"K meets the win rule at {k} passes against A's {a} with "
        f"{_fmt_tokens(cell['k_tokens'])} tokens per accepted change "
        f"against a limit of {limit}, and no possible discordant "
        f"split changes that."
    )


def format_table(cells):
    """The table as plain text, one line per cell.

    Discordant splits print as b/c with the one-sided p-value for A
    beating K after the colon, so 4/0:0.0625 means four tasks A
    passes and K fails, none the other way, p = 0.0625.
    """
    lines = [
        "a   k   pass?  tokens?  win?  discordant b/c:p (A beats K)",
    ]
    for cell in cells:
        splits = " ".join(
            f"{row['b']}/{row['c']}:{row['p_value']:.4f}"
            for row in cell["discordant"]
        )
        lines.append(
            f"{cell['a']:<4}{cell['k']:<4}"
            f"{'yes' if cell['pass_criterion'] else 'no':<7}"
            f"{'yes' if cell['token_criterion'] else 'no':<9}"
            f"{'yes' if cell['win'] else 'no':<6}{splits}"
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Win-rule table for arm K against arm A on "
                    "14 paired tasks.")
    parser.add_argument("--a-tokens", type=float,
                        default=DEFAULT_A_TOKENS,
                        help="arm A mean tokens per accepted change "
                             "(default: 39000)")
    parser.add_argument("--k-tokens", type=float, required=True,
                        help="arm K mean tokens per accepted change")
    parser.add_argument("--sentences", action="store_true",
                        help="also print the one-sentence reading of "
                             "each cell")
    args = parser.parse_args(argv)
    cells = winrule_table(args.k_tokens, args.a_tokens)
    print(format_table(cells))
    if args.sentences:
        print()
        for cell in cells:
            print(f"a={cell['a']} k={cell['k']}: {win_sentence(cell)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
