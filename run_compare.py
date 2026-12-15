#!/usr/bin/env python3
"""Compare vault passes across runs, honestly at small n.

Usage:
    python3 run_compare.py --scores scores.csv
    python3 run_compare.py --scores scores.csv \
        v10_digest.txt v11_digest.txt
    python3 run_compare.py --scores scores.csv \
        path/to/v10 path/to/v11

Why: queue 20 (doc 44) job 2. A task-by-run table of
vault pass, per-run counts with exact Clopper-Pearson
intervals, discordant pairs between each pair of runs,
and an exact sign test p for each pair. Where n forces
it, the verdict line says can't tell, in those words,
instead of dressing a wobble up as a finding.

Inputs:
  - --scores is required: a CSV with columns
    run,task,vault_rc (doc 44, OPENED). vault_rc 0 is a
    vault pass; any other integer isn't. The phrase is
    vault pass, never accepted. The CSV is the only
    source of pass facts; nothing here reads a patch or
    a score file, and real score files are NOT OPENED
    here, so this tool is UNTESTED against a real capture
    and every fixture is synthetic.
  - Optional positional inputs are digest outputs (text
    files in run_digest.py's format) or batch-output
    directories. They don't add pass facts. They're a
    cross-check: the run label is the file stem or
    directory name, it must appear in the CSV, and the
    task labels it carries must match the CSV's tasks
    for that run. A mismatch fails closed with exit 2,
    because comparing runs whose task sets quietly
    differ is how screening numbers lie. Digest task
    lines are recognized by the "label: rc=" shape;
    summary, skipped, and self-check lines are ignored.
    A directory's tasks are its trajectory file stems
    (JSON with a messages list; the receipt and other
    non-trajectory JSON are skipped, same rule as
    run_digest.py, duplicated here so this file stands
    alone). Labels from a digest or directory are matched
    to CSV task labels with run_digest.py's rule: exact,
    or the CSV label is a separator-delimited token of
    the stem. An unmatched or ambiguous label fails.

Statistics, exact and small-n honest:
  - Clopper-Pearson 95 percent interval per run, by
    bisection on the binomial CDF (standard library
    only, no beta function needed). At n=6 the intervals
    are wide on purpose: 3/6 is about 0.118 to 0.882.
  - Discordant pairs per run pair, over tasks scored in
    both runs: b tasks pass only in the first run, c
    pass only in the second. Tasks missing from either
    run aren't counted as discordant or concordant;
    they're reported as unshared and excluded, loudly.
  - Exact sign test, two-sided: under no difference,
    each discordant task is a coin flip, so p is the
    binomial tail probability of a split at least as
    lopsided as b against c. With zero discordant tasks
    p is 1.0 and the verdict is can't tell, because two
    identical runs say nothing about which is better.
  - Verdict per pair: can't tell unless p is below 0.05,
    and even then the line says screening signal, not
    evidence, because n=6 screening can't carry more.
    For scale: at 6 shared tasks the only split that
    clears 0.05 is 6 discordant tasks all one way
    (p = 0.03125); 5 against 0 gives p = 0.0625 and
    still reads can't tell. That's the honest shape of
    this experiment's resolution, printed in the output
    so nobody has to take it on faith.

Fail-closed rules: a missing or malformed CSV, a header
that isn't exactly run,task,vault_rc in some order, a
non-integer vault_rc, a duplicate run and task pair, an
empty label, fewer than two runs, a positional input
whose run label isn't in the CSV, and any task-set
mismatch all exit 2 with a plain reason on stderr. Good
rows still print when a cross-check fails, so the table
is there to look at while the error gets fixed.

Self-check line at the end verifies the table against
the per-run counts and the discordant arithmetic
(b plus c plus concordant equals shared tasks, per
pair). It checks internal consistency only.

Exit codes: 0 = compared cleanly, 2 = bad input or a
failed cross-check or self-check.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from itertools import combinations
from pathlib import Path

DIGEST_LINE_RE = re.compile(r"^([^:\s][^:]*): rc=")
RECEIPT_NAME = "canary-receipt.json"


def binom_cdf(k, n, p):
    """P(X <= k) for X binomial(n, p), summed directly."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    total = 0.0
    for i in range(k + 1):
        total += math.comb(n, i) * p ** i \
            * (1 - p) ** (n - i)
    return total


def clopper_pearson(k, n, alpha=0.05):
    """Exact two-sided interval for k passes in n tasks."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must sit inside 0..n")
    if k == 0:
        low = 0.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = (lo + hi) / 2
            # P(X >= k) rises with p; want it = alpha/2.
            if 1 - binom_cdf(k - 1, n, mid) > alpha / 2:
                hi = mid
            else:
                lo = mid
        low = (lo + hi) / 2
    if k == n:
        high = 1.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = (lo + hi) / 2
            # P(X <= k) falls with p; want it = alpha/2.
            if binom_cdf(k, n, mid) > alpha / 2:
                lo = mid
            else:
                hi = mid
        high = (lo + hi) / 2
    return low, high


def sign_test_p(b, c):
    """Exact two-sided sign test p for b against c."""
    n = b + c
    if n == 0:
        return 1.0
    smaller = min(b, c)
    tail = sum(math.comb(n, i) for i in range(smaller + 1))
    return min(1.0, 2 * tail / 2 ** n)


def parse_scores(path):
    """({run: {task: passed}}, [runs], [tasks]) or raise."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"can't read scores CSV: {exc}")
    rows = list(csv.reader(text.splitlines()))
    if not rows:
        raise ValueError("scores CSV is empty")
    header = [cell.strip() for cell in rows[0]]
    if sorted(header) != ["run", "task", "vault_rc"]:
        raise ValueError(
            "scores header must be run,task,vault_rc")
    col = {name: header.index(name) for name in header}
    scores = {}
    runs = []
    tasks = []
    for line_no, row in enumerate(rows[1:], start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != 3:
            raise ValueError(
                f"scores line {line_no} hasn't 3 fields")
        run = row[col["run"]].strip()
        task = row[col["task"]].strip()
        raw_rc = row[col["vault_rc"]].strip()
        if not run or not task:
            raise ValueError(
                f"scores line {line_no} has an empty "
                f"run or task")
        try:
            rc = int(raw_rc)
        except ValueError:
            raise ValueError(
                f"scores line {line_no} vault_rc isn't "
                f"an integer")
        if run not in scores:
            scores[run] = {}
            runs.append(run)
        if task in scores[run]:
            raise ValueError(
                f"scores lists one run and task twice "
                f"(line {line_no})")
        scores[run][task] = (rc == 0)
        if task not in tasks:
            tasks.append(task)
    if len(runs) < 2:
        raise ValueError(
            "scores CSV needs at least two runs to compare")
    if not tasks:
        raise ValueError("scores CSV has no task rows")
    return scores, runs, tasks


def digest_labels(path):
    """Task labels from a run_digest.py output file."""
    labels = []
    for line in path.read_text(
            encoding="utf-8").splitlines():
        match = DIGEST_LINE_RE.match(line)
        if match:
            labels.append(match.group(1).strip())
    return labels


def directory_labels(path):
    """Trajectory stems in a batch-output directory."""
    labels = []
    for file_path in sorted(path.rglob("*.json")):
        if file_path.name == RECEIPT_NAME:
            continue
        try:
            data = json.loads(
                file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError):
            raise ValueError(
                f"{file_path.stem}: unreadable or "
                f"invalid JSON")
        is_traj = isinstance(data, list) or (
            isinstance(data, dict) and any(
                isinstance(data.get(key), list)
                for key in ("messages", "trajectory",
                            "history")))
        if is_traj:
            labels.append(file_path.stem)
    return labels


def match_label(stem, labels):
    hits = []
    tokens = re.split(r"[^A-Za-z0-9]+", stem)
    for label in labels:
        if stem == label or stem.endswith("-" + label) \
                or stem.endswith("_" + label) \
                or label in tokens:
            hits.append(label)
    if len(hits) > 1:
        raise ValueError("stem matches two task labels")
    return hits[0] if hits else None


def cross_check(inputs, scores):
    """Error strings for positional digest/dir inputs."""
    errors = []
    for path in inputs:
        run = path.stem if path.is_file() else path.name
        if run not in scores:
            errors.append(
                f"{run}: run label isn't in the scores "
                f"CSV")
            continue
        try:
            if path.is_dir():
                stems = directory_labels(path)
            elif path.is_file():
                stems = digest_labels(path)
            else:
                errors.append(f"{run}: no such input")
                continue
        except (OSError, UnicodeDecodeError,
                ValueError) as exc:
            errors.append(f"{run}: {exc}")
            continue
        matched = set()
        for stem in stems:
            try:
                hit = match_label(stem, scores[run])
            except ValueError:
                errors.append(
                    f"{stem}: matches two task labels")
                continue
            if hit is None:
                errors.append(
                    f"{stem}: task isn't in the scores "
                    f"CSV for run {run}")
            elif hit in matched:
                errors.append(
                    f"{stem}: task listed twice for "
                    f"run {run}")
            else:
                matched.add(hit)
        for task in scores[run]:
            if task not in matched:
                errors.append(
                    f"{task}: in scores for run {run} "
                    f"but not in the digest or directory")
    return errors


def compare(scores, runs, tasks):
    """(lines, consistent) for the comparison table."""
    lines = []
    lines.append("task: " + " ".join(runs))
    for task in tasks:
        cells = []
        for run in runs:
            if task not in scores[run]:
                cells.append("-")
            else:
                cells.append(
                    "1" if scores[run][task] else "0")
        lines.append(f"{task}: " + " ".join(cells))
    consistent = True
    for run in runs:
        n = len(scores[run])
        k = sum(scores[run].values())
        low, high = clopper_pearson(k, n)
        lines.append(
            f"run {run}: vault_pass={k}/{n} "
            f"clopper_pearson_95=[{low:.3f}, {high:.3f}]")
        if k != sum(1 for t in tasks
                    if scores[run].get(t)):
            consistent = False
    for first, second in combinations(runs, 2):
        shared = [t for t in tasks
                  if t in scores[first]
                  and t in scores[second]]
        unshared = len(tasks) - len(shared)
        b = sum(1 for t in shared
                if scores[first][t]
                and not scores[second][t])
        c = sum(1 for t in shared
                if scores[second][t]
                and not scores[first][t])
        concordant = len(shared) - b - c
        if b + c + concordant != len(shared):
            consistent = False
        p = sign_test_p(b, c)
        if p < 0.05:
            verdict = ("screening signal, not evidence "
                       "(n=6 screening)")
        else:
            verdict = "can't tell at this n"
        lines.append(
            f"pair {first} vs {second}: shared="
            f"{len(shared)} unshared={unshared} "
            f"discordant {first}_only={b} "
            f"{second}_only={c} concordant={concordant} "
            f"sign_test_p={p:.4f} verdict={verdict}")
    lines.append(
        "note: at 6 shared tasks only 6 discordant tasks "
        "all one way clears p<0.05 (p=0.03125); 5 against "
        "0 is p=0.0625 and still can't tell. n=6 is "
        "screening: signals, not evidence.")
    lines.append(
        f"self_check={'ok' if consistent else 'fail'} "
        f"runs={len(runs)} tasks={len(tasks)} "
        f"counts_consistent="
        f"{'yes' if consistent else 'no'}")
    return lines, consistent


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare vault passes across runs.")
    parser.add_argument("--scores", required=True,
                        type=Path)
    parser.add_argument("inputs", nargs="*", type=Path)
    args = parser.parse_args(argv)
    try:
        scores, runs, tasks = parse_scores(args.scores)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, consistent = compare(scores, runs, tasks)
    for line in lines:
        print(line)
    failed = not consistent
    for error in cross_check(args.inputs, scores):
        print(f"error: {error}", file=sys.stderr)
        failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
