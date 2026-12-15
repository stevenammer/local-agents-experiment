#!/usr/bin/env python3
"""Compare two paired result tables, task by task.

Usage:
    python3 compare_runs.py A.csv B.csv
    python3 compare_runs.py --label-a Kaggle --label-b Colab a.json b.tsv
    python3 compare_runs.py --json A.csv B.csv

Each input is one run's results: a task id and whether it passed.
Three shapes are accepted, picked by file suffix (.json, .tsv, else
comma separated) and, for JSON, by content:

- CSV or TSV with a header row naming an id column (task_id, task,
  or id) and a result column (result, pass, passed, or status).
  Extra columns are ignored. A headerless two-column file also
  works: a first row counts as a header only when it names both
  columns, so a data row like "t1,passed" isn't mistaken for one.
- JSON list of objects, for example
  [{"task_id": "t1", "passed": true}, {"task_id": "t2", "result": "fail"}]
- JSON object mapping task id to result, for example
  {"t1": true, "t2": "fail"}

Result values may be true/false, 1/0, or pass/passed/fail/failed
(yes/no and y/n also work). Anything else is an error, and so is a
repeated task id in one file, because silently keeping one copy
would hide a broken table.

Only tasks present in both files are paired. Tasks in just one file
are listed in the report but don't enter the counts, since they
can't say anything about the difference between the runs.

The p-value is the exact two-sided sign test on the discordant
pairs (A only versus B only), using the same formula as
winrule_table.py: the binomial helpers below are copied from it
unchanged, so this file stands on its own. Concordance is the share
of paired tasks where both runs agree, as a percent.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys

ALTERNATIVES = ("two-sided", "greater", "less")
ID_COLUMNS = ("task_id", "task", "id")
RESULT_COLUMNS = ("result", "pass", "passed", "status")
TRUE_WORDS = {"pass", "passed", "true", "yes", "y", "1"}
FALSE_WORDS = {"fail", "failed", "false", "no", "n", "0"}


# Copied from winrule_table.py, unchanged, so the sign test here is
# exactly the one the win rule uses. See the module docstring.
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


def parse_result(value):
    """One result value as a bool, or raise ValueError."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        word = value.strip().lower()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
    raise ValueError(f"can't read result value: {value!r}")


def _add(results, task_id, value):
    task_id = str(task_id).strip()
    if not task_id:
        raise ValueError("empty task id")
    if task_id in results:
        raise ValueError(f"duplicate task id: {task_id!r}")
    results[task_id] = parse_result(value)


def parse_json(text):
    data = json.loads(text)
    results = {}
    if isinstance(data, dict):
        for task_id, value in data.items():
            _add(results, task_id, value)
        return results
    if isinstance(data, list):
        for row in data:
            if not isinstance(row, dict):
                raise ValueError(f"JSON row isn't an object: {row!r}")
            task_id = next((row[c] for c in ID_COLUMNS if c in row), None)
            value = next((row[c] for c in RESULT_COLUMNS if c in row), None)
            if task_id is None or value is None:
                raise ValueError(
                    f"JSON row needs an id and a result column: {row!r}")
            _add(results, task_id, value)
        return results
    raise ValueError("JSON input must be a list of rows or an id mapping")


def parse_delimited(text, delimiter):
    rows = [row for row in csv.reader(io.StringIO(text),
                                       delimiter=delimiter)
            if row and any(cell.strip() for cell in row)]
    if not rows:
        return {}
    header = [cell.strip().lower() for cell in rows[0]]
    id_at = next((header.index(c) for c in ID_COLUMNS if c in header), None)
    result_at = next(
        (header.index(c) for c in RESULT_COLUMNS if c in header), None)
    if id_at is None or result_at is None:
        # No full header, so every row is data, first two columns.
        # A stray header row still errors, since its result cell
        # won't parse as pass or fail.
        id_at, result_at, body = 0, 1, rows
    else:
        body = rows[1:]
    results = {}
    for row in body:
        if len(row) <= max(id_at, result_at):
            raise ValueError(f"row is too short: {row!r}")
        _add(results, row[id_at], row[result_at])
    return results


def load_results(path):
    """Read one result table from a .json, .tsv, or .csv file."""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if path.lower().endswith(".json"):
        return parse_json(text)
    if path.lower().endswith(".tsv"):
        return parse_delimited(text, "\t")
    return parse_delimited(text, ",")


def compare(a_results, b_results):
    """Paired counts for two {task_id: passed} mappings."""
    paired = sorted(set(a_results) & set(b_results))
    both_pass = sum(1 for t in paired if a_results[t] and b_results[t])
    a_only = sum(1 for t in paired if a_results[t] and not b_results[t])
    b_only = sum(1 for t in paired if b_results[t] and not a_results[t])
    both_fail = sum(1 for t in paired
                    if not a_results[t] and not b_results[t])
    discordant = a_only + b_only
    return {
        "paired": len(paired),
        "both_pass": both_pass,
        "a_only": a_only,
        "b_only": b_only,
        "both_fail": both_fail,
        "discordant": discordant,
        "p_value": sign_test(a_only, b_only)["p_value"],
        "concordance_percent": (
            100.0 * (both_pass + both_fail) / len(paired)
            if paired else None),
        "only_in_a": sorted(set(a_results) - set(b_results)),
        "only_in_b": sorted(set(b_results) - set(a_results)),
    }


def format_report(stats, label_a="A", label_b="B"):
    lines = [
        f"paired tasks: {stats['paired']}",
        f"both pass:    {stats['both_pass']}",
        f"{label_a} only: {stats['a_only']}",
        f"{label_b} only: {stats['b_only']}",
        f"both fail:    {stats['both_fail']}",
        f"discordant:   {stats['discordant']}",
        f"sign test p (two-sided, exact): {stats['p_value']:.4g}",
    ]
    if stats["concordance_percent"] is None:
        lines.append("concordance:  n/a (no paired tasks)")
    else:
        lines.append(
            f"concordance:  {stats['concordance_percent']:.1f}%")
    if stats["only_in_a"]:
        lines.append(
            f"only in {label_a}: {', '.join(stats['only_in_a'])}")
    if stats["only_in_b"]:
        lines.append(
            f"only in {label_b}: {', '.join(stats['only_in_b'])}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Paired comparison of two result tables.")
    parser.add_argument("file_a", help="first result table (.csv/.tsv/.json)")
    parser.add_argument("file_b", help="second result table")
    parser.add_argument("--label-a", default="A")
    parser.add_argument("--label-b", default="B")
    parser.add_argument("--json", action="store_true",
                        help="print the counts as JSON instead of text")
    args = parser.parse_args(argv)
    try:
        stats = compare(load_results(args.file_a),
                        load_results(args.file_b))
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(stats, indent=2))
    else:
        print(format_report(stats, args.label_a, args.label_b))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
