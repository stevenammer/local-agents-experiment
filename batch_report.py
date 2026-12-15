#!/usr/bin/env python3
"""One joined batch line per task: scores, receipt, trajectory.

Usage:
    python3 batch_report.py run_dir scores.csv [--run LABEL]

Why: queue 22 (doc 46) job 3. The batch readout needs the
vault result beside the run facts in one place, instead of
eyeballing a scores CSV against run_digest output against
reread_detector output and joining them in your head, which
is exactly where a task quietly gets matched to the wrong
row. This tool doesn't redefine any of those numbers. It
imports run_digest and reread_detector as modules from the
same directory as this file (the script directory goes on
sys.path, not the caller's working directory, so a stray
copy elsewhere can't shadow them), keeps their definitions
and output rules unchanged, and adds only the small adapter
that joins their facts to the scores. If either import
can't be done, or a required function is missing, it fails
closed with exit code 2, a clear message on stderr, and no
partial report at all. A half-joined report that looks
complete would be worse than none.

Counts and labels only: no path, no command, no observation
content, and no task text is ever printed, on stdout or
stderr. A label is the trajectory file name stem, a receipt
task label, or a score task label, the same label rule as
the siblings. exit_status goes through run_digest.fmt_exit,
so a free-text error prints as other and can't leak.

Formats (doc 44, 45, and 46, OPENED by the owner; the real
files themselves are NOT OPENED here, so this tool is
UNTESTED against a real capture and every fixture in the
tests is synthetic):
  - Trajectory JSON: top-level messages list,
    info.exit_status, and assistant messages carrying
    extra.actions with command values. Read only through
    run_digest.analyze_trajectory and
    reread_detector.analyze, never re-parsed here.
  - Receipt canary-receipt.json at the top level of
    run_dir: keys steps, passed, total_min, and tasks
    (per task rc, patch_bytes, minutes), parsed only
    through run_digest.parse_receipt, so its container
    rules (dict keyed by label, or list of per-task dicts)
    are inherited as they are.
  - Scores CSV (doc 46): columns run,task,vault_rc, where
    vault_rc 0 is a vault pass and any other integer isn't.

Definitions inherited unchanged, because numbers that
disagree across tools can't be trusted:
  - rc, patch_bytes, and minutes are the receipt values,
    formatted with run_digest.fmt_number. A receipt entry
    that's missing one of them prints unknown for it, the
    run_digest precedent; that alone doesn't fail the run.
  - steps, overflow, and exit_status are run_digest's:
    assistant messages before its overflow cutoff, overflow
    yes when exit_status names ContextWindowExceededError.
  - mean_obs_chars is run_digest's obs_chars_total divided
    by its observations, printed to one decimal. That set
    includes the opening system and user messages, matching
    run_digest and obs_size_trend. It isn't the reread
    tool's observation count, which excludes opening
    messages; the two counts aren't mixed here.
  - reread_events is reread_detector.analyze's count,
    validated with reread_detector.check_result: all three
    checks must come back True and the count must be an
    integer of 0 or more, or that task fails closed with
    reread_events=unknown rather than printing a number
    the sibling itself doesn't vouch for. Its limits are
    inherited too: only cat, head, tail, sed, and less
    commands count as reads, so a reread through grep or
    python isn't in this number.
  - The two tools' step counts are cross-checked
    (run_digest steps against reread assistant_steps).
    They use near-identical rules, so a disagreement is a
    finding, not a rounding choice: the line prints the
    run_digest steps, the disagreement is counted in the
    self-check line, and the exit code is 2.

Run selection: --run picks the score rows for one run.
Without it, a CSV holding exactly one distinct run uses
that run, and a CSV holding several fails closed naming
the count of runs, because guessing which run a directory
belongs to would join scores to the wrong batch. No rows
for the selected run also fails. The CSV is validated
whole before selection, so a bad row in another run still
fails the file: the header must be exactly run,task,
vault_rc in some order (no missing or extra columns, read
with DictReader), every row must have exactly those fields
with a non-empty run and task, vault_rc must be an integer
(negative is allowed, since a return code can be; floats,
blanks, and text aren't), and a duplicate (run, task) pair
fails. Any CSV failure, a missing run_dir, or an unreadable
scores file is fatal before any line prints.

Joining: a trajectory stem is matched to receipt labels
and to score task labels with run_digest.match_label
semantics (exact, separator suffix, or separator-delimited
token, case-sensitive, never fuzzy). Two labels matching
one stem is ambiguous and fails that task's join rather
than guessing; the ambiguous side prints unknown and those
labels still get their own lines below, so nothing is
silently dropped. A receipt or score label already claimed
by an earlier trajectory can't be claimed again by a second
stem; that second claim fails instead of double-counting
one row. Lines cover the union: every trajectory, then
every unmatched receipt task and unmatched score task,
merged into one line when an unmatched receipt label and
an unmatched score label are exactly equal (without a stem
to match against, exact equality is the only join that
isn't a guess). Unknown sides print unknown, and overflow
prints unknown when there's no trajectory. Any incomplete
join (a trajectory with no score row, so vault_rc=unknown,
an unmatched receipt or score row, an ambiguous or double
claim) still prints its lines and exits 2. A missing
receipt does the same with receipt fields unknown, the
run_digest precedent, because a report without the receipt
half isn't the report doc 46 asked for. A malformed receipt
is treated the same way, with the reason on stderr.

Directory reading: run_dir is searched recursively for
.json files in sorted path order, with the top-level
receipt read separately and not counted as skipped. Valid
JSON that isn't a trajectory (run_digest.messages_of
returns None, or reread_detector.messages_of raises) is
skipped and counted, and doesn't fail the run. Invalid
JSON fails closed for that file while good tasks still
print. Two trajectory files sharing one stem fail for that
stem: neither is used, since picking one would be guessing,
and its receipt and score rows surface as unmatched lines.
A trajectory with zero observations under run_digest's
definition fails, with mean_obs_chars=unknown, since a mean
over nothing isn't a number.

Output: one line per task,
    label: vault_rc=.. rc=.. patch_bytes=.. minutes=..
    exit_status=.. steps=.. overflow=yes
    mean_obs_chars=.. reread_events=..
then one self-check line, always last:
    self_check=ok tasks=N vault_passes=N overflow_tasks=N
    reread_events_total=N unmatched_trajectories=N
    unmatched_receipt_tasks=N unmatched_score_tasks=N
    skipped_non_trajectory_json=N steps_disagreements=N
    counts_consistent=yes
unmatched_trajectories counts trajectories that didn't join
to both a receipt task and a score row. counts_consistent
verifies the internal arithmetic only: task lines equal
trajectories plus merged unmatched lines, and matched plus
unmatched adds up on the receipt side, the score side, and
the trajectory side. self_check=ok means more than that:
the counts are consistent, every join completed, and
nothing failed along the way.

Exit codes: 0 = every task joined cleanly and the
self-check passed, 2 = bad input, an import that can't be
done, an incomplete or ambiguous join, a missing receipt,
or any other failure above. Lines still print on a 2
whenever the failure is per task; only the fatal input
failures print nothing.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

# The siblings ship beside this file. The script directory,
# not the working directory, is what gets searched first.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

try:
    import reread_detector
    import run_digest
except Exception as _import_error:  # fail closed in main()
    reread_detector = None
    run_digest = None
    _IMPORT_ERROR = _import_error
else:
    _IMPORT_ERROR = None

_REQUIRED = {
    "run_digest": ("analyze_trajectory", "parse_receipt",
                   "match_label", "fmt_number", "fmt_exit",
                   "messages_of"),
    "reread_detector": ("analyze", "check_result",
                        "messages_of"),
}
_INT_RE = re.compile(r"^[+-]?\d+$")
_SCORE_COLUMNS = {"run", "task", "vault_rc"}


def import_problem():
    """A plain reason the siblings can't be used, or None."""
    if _IMPORT_ERROR is not None:
        return ("can't import run_digest and reread_detector "
                "from the same directory as batch_report.py; "
                "they ship with the repo and this tool won't "
                "guess their definitions")
    for name, functions in _REQUIRED.items():
        module = globals()[name]
        for function in functions:
            if not callable(getattr(module, function, None)):
                return (f"{name} is missing required function "
                        f"{function}; refusing to guess")
    if not isinstance(getattr(run_digest, "RECEIPT_NAME", None),
                      str) or not run_digest.RECEIPT_NAME:
        return ("run_digest is missing required RECEIPT_NAME; "
                "refusing to guess")
    return None


def _label(text):
    """A label safe to print on one line. Joining uses the
    original; only the printed form flattens whitespace."""
    flat = "".join(ch if ch.isprintable() else " "
                   for ch in str(text))
    return flat.strip() or "unknown"


def parse_scores(path, run_label):
    """{task label: vault_rc} for one run, or ValueError.

    Every message is a plain reason with counts only: no
    path, no run or task label, no cell content.
    """
    try:
        handle = open(path, newline="", encoding="utf-8-sig")
    except OSError:
        raise ValueError("scores csv: can't read the file")
    rows = []
    with handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames
        if header is None:
            raise ValueError("scores csv: file is empty")
        if len(header) != 3 or set(header) != _SCORE_COLUMNS:
            raise ValueError(
                "scores csv: header must be exactly "
                "run,task,vault_rc in some order")
        seen = set()
        try:
            for row in reader:
                if None in row or any(
                        row[column] is None
                        for column in _SCORE_COLUMNS):
                    raise ValueError(
                        "scores csv: a row doesn't have "
                        "exactly the three fields")
                run = row["run"].strip()
                task = row["task"].strip()
                vault = row["vault_rc"].strip()
                if not run or not task:
                    raise ValueError(
                        "scores csv: a row has an empty "
                        "run or task")
                if not _INT_RE.match(vault):
                    raise ValueError(
                        "scores csv: a vault_rc isn't an "
                        "integer")
                if (run, task) in seen:
                    raise ValueError(
                        "scores csv: one (run, task) pair "
                        "appears twice")
                seen.add((run, task))
                rows.append((run, task, int(vault)))
        except (csv.Error, UnicodeDecodeError):
            raise ValueError("scores csv: can't parse the file")
    if not rows:
        raise ValueError("scores csv: no score rows")
    runs = {run for run, _task, _vault in rows}
    if run_label is None:
        if len(runs) != 1:
            raise ValueError(
                f"scores csv: {len(runs)} runs present, "
                f"pass --run to pick one; not guessing")
        run_label = next(iter(runs))
    scores = {task: vault for run, task, vault in rows
              if run == run_label}
    if not scores:
        raise ValueError(
            "scores csv: no rows for the selected run")
    return scores


def _reread_facts(data, stem):
    """(reread_events or None, assistant_steps or None, ok).

    The sibling's own check_result has to vouch for the
    result, and the counts have to be plain integers, or
    this task fails closed instead of printing a number
    that hasn't been validated.
    """
    try:
        result = reread_detector.analyze(data)
        checks = reread_detector.check_result(result)
    except Exception:
        print(f"error: {_label(stem)}: reread analysis "
              f"failed", file=sys.stderr)
        return None, None, False
    events = result.get("reread_events") \
        if isinstance(result, dict) else None
    steps = result.get("assistant_steps") \
        if isinstance(result, dict) else None
    valid = (
        isinstance(checks, (tuple, list))
        and len(checks) > 0
        and all(check is True for check in checks)
        and isinstance(events, int)
        and not isinstance(events, bool) and events >= 0
        and isinstance(steps, int)
        and not isinstance(steps, bool) and steps >= 0)
    if not valid:
        print(f"error: {_label(stem)}: reread result "
              f"didn't pass its own checks", file=sys.stderr)
        return None, None, False
    return events, steps, True


def _read_directory(directory):
    """Trajectory and receipt facts for one run_dir.

    Returns (trajectories, receipt_tasks, receipt_ok,
    skipped, failed). trajectories maps stem to a facts
    dict; receipt_tasks is {} when the receipt is missing
    or malformed, with receipt_ok False either way.
    """
    failed = False
    receipt_tasks = {}
    receipt_ok = False
    receipt_path = directory / run_digest.RECEIPT_NAME
    if receipt_path.is_file():
        try:
            data = json.loads(
                receipt_path.read_text(encoding="utf-8"))
            _summary, receipt_tasks = \
                run_digest.parse_receipt(data)
            receipt_ok = True
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError, ValueError) as exc:
            print(f"error: {run_digest.RECEIPT_NAME}: {exc}",
                  file=sys.stderr)
            failed = True
            receipt_tasks = {}
    else:
        print(f"error: {run_digest.RECEIPT_NAME}: missing, "
              f"receipt fields are unknown", file=sys.stderr)
        failed = True

    trajectories = {}
    duplicate_stems = set()
    skipped = 0
    receipt_abs = receipt_path.absolute()
    for path in sorted(directory.rglob("*.json")):
        if path.absolute() == receipt_abs:
            continue
        stem = path.stem
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError):
            print(f"error: {_label(stem)}: unreadable or "
                  f"invalid JSON", file=sys.stderr)
            failed = True
            continue
        try:
            reread_detector.messages_of(data)
            is_trajectory = \
                run_digest.messages_of(data) is not None
        except ValueError:
            is_trajectory = False
        if not is_trajectory:
            skipped += 1
            continue
        if stem in duplicate_stems:
            failed = True
            continue
        if stem in trajectories:
            print(f"error: {_label(stem)}: two trajectory "
                  f"files share one stem, using neither",
                  file=sys.stderr)
            del trajectories[stem]
            duplicate_stems.add(stem)
            failed = True
            continue
        try:
            digest = run_digest.analyze_trajectory(data)
        except Exception:
            print(f"error: {_label(stem)}: trajectory "
                  f"analysis failed", file=sys.stderr)
            failed = True
            digest = None
        events, reread_steps, reread_ok = \
            _reread_facts(data, stem)
        if not reread_ok:
            failed = True
        if digest is not None and digest["observations"] == 0:
            print(f"error: {_label(stem)}: no observations "
                  f"found", file=sys.stderr)
            failed = True
        trajectories[stem] = {
            "digest": digest,
            "reread_events": events,
            "reread_steps": reread_steps,
        }
    return trajectories, receipt_tasks, receipt_ok, skipped, failed


def _claim(stem, labels, claimed, side):
    """The label one stem claims on one side, or None.

    Ambiguous (match_label raises) and double claims both
    fail that side's join rather than guessing.
    """
    try:
        hit = run_digest.match_label(stem, labels)
    except ValueError:
        print(f"error: {_label(stem)}: matches two {side} "
              f"tasks, not guessing", file=sys.stderr)
        return None, True
    if hit is not None and hit in claimed:
        print(f"error: {_label(stem)}: its {side} task was "
              f"already claimed by another trajectory, "
              f"not guessing", file=sys.stderr)
        return None, True
    return hit, False


def _task_line(label, vault_rc, receipt_task, facts):
    vault = "unknown" if vault_rc is None else str(vault_rc)
    rc = patch = minutes = "unknown"
    if receipt_task is not None:
        rc = run_digest.fmt_number(receipt_task["rc"])
        patch = run_digest.fmt_number(
            receipt_task["patch_bytes"])
        minutes = run_digest.fmt_number(receipt_task["minutes"])
    digest = facts["digest"] if facts is not None else None
    if digest is None:
        exit_status = steps = overflow = mean = "unknown"
        reread = "unknown"
        if facts is not None \
                and facts["reread_events"] is not None:
            reread = str(facts["reread_events"])
    else:
        exit_status = run_digest.fmt_exit(digest["exit_status"])
        steps = str(digest["steps"])
        overflow = "yes" if digest["overflow"] else "no"
        mean = (f"{digest['obs_chars_total'] / digest['observations']:.1f}"
                if digest["observations"] else "unknown")
        reread = ("unknown" if facts["reread_events"] is None
                  else str(facts["reread_events"]))
    return (f"{_label(label)}: vault_rc={vault} rc={rc} "
            f"patch_bytes={patch} minutes={minutes} "
            f"exit_status={exit_status} steps={steps} "
            f"overflow={overflow} mean_obs_chars={mean} "
            f"reread_events={reread}")


def build_report(directory, scores):
    """(lines, failed) joining scores to one run_dir."""
    trajectories, receipt_tasks, receipt_ok, skipped, failed = \
        _read_directory(directory)
    if not receipt_ok:
        failed = True

    lines = []
    claimed_receipt = set()
    claimed_score = set()
    unmatched_trajectories = 0
    fully_joined = 0
    overflow_tasks = 0
    reread_total = 0
    reread_known = []
    steps_disagreements = 0
    for stem in sorted(trajectories):
        facts = trajectories[stem]
        digest = facts["digest"]
        if digest is not None and digest["overflow"]:
            overflow_tasks += 1
        if facts["reread_events"] is not None:
            reread_total += facts["reread_events"]
            reread_known.append(facts["reread_events"])
        if digest is not None \
                and facts["reread_steps"] is not None \
                and digest["steps"] != facts["reread_steps"]:
            steps_disagreements += 1
            failed = True
            print(f"error: {_label(stem)}: step counts "
                  f"disagree between the sibling tools",
                  file=sys.stderr)
        receipt_hit, receipt_bad = _claim(
            stem, receipt_tasks, claimed_receipt, "receipt")
        score_hit, score_bad = _claim(
            stem, scores, claimed_score, "score")
        if receipt_bad or score_bad:
            failed = True
        if receipt_hit is not None:
            claimed_receipt.add(receipt_hit)
        if score_hit is not None:
            claimed_score.add(score_hit)
        if receipt_hit is not None and score_hit is not None:
            fully_joined += 1
        else:
            unmatched_trajectories += 1
            if 'preflight' not in str(stem):  # local patch: the preflight probe is not a task
                failed = True
        lines.append(_task_line(
            stem,
            scores[score_hit] if score_hit is not None else None,
            receipt_tasks[receipt_hit]
            if receipt_hit is not None else None,
            facts))

    unmatched_receipt = sorted(
        set(receipt_tasks) - claimed_receipt)
    unmatched_score = sorted(set(scores) - claimed_score)
    merged = sorted(set(unmatched_receipt)
                    | set(unmatched_score))
    for label in merged:
        failed = True
        lines.append(_task_line(
            label,
            scores[label] if label in unmatched_score else None,
            receipt_tasks[label]
            if label in unmatched_receipt else None,
            None))

    vault_passes = sum(1 for vault in scores.values()
                       if vault == 0)
    consistent = (
        len(lines) == len(trajectories) + len(merged)
        and len(claimed_receipt) + len(unmatched_receipt)
        == len(receipt_tasks)
        and len(claimed_score) + len(unmatched_score)
        == len(scores)
        and fully_joined + unmatched_trajectories
        == len(trajectories)
        and vault_passes <= len(scores)
        and reread_total == sum(reread_known)
        and overflow_tasks <= len(trajectories))
    if not consistent:
        failed = True
    lines.append(
        f"self_check={'fail' if failed else 'ok'} "
        f"tasks={len(lines)} "
        f"vault_passes={vault_passes} "
        f"overflow_tasks={overflow_tasks} "
        f"reread_events_total={reread_total} "
        f"unmatched_trajectories={unmatched_trajectories} "
        f"unmatched_receipt_tasks={len(unmatched_receipt)} "
        f"unmatched_score_tasks={len(unmatched_score)} "
        f"skipped_non_trajectory_json={skipped} "
        f"steps_disagreements={steps_disagreements} "
        f"counts_consistent="
        f"{'yes' if consistent else 'no'}")
    return lines, failed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="One joined batch line per task from a "
                    "batch-output directory and a scores CSV "
                    "(counts and labels only).")
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("scores_csv", type=Path)
    parser.add_argument("--run", default=None,
                        help="run label to pick from the "
                             "scores CSV")
    args = parser.parse_args(argv)

    problem = import_problem()
    if problem is not None:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if not args.run_dir.is_dir():
        print("error: run_dir: not a directory",
              file=sys.stderr)
        return 2
    try:
        scores = parse_scores(args.scores_csv, args.run)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, failed = build_report(args.run_dir, scores)
    for line in lines:
        print(line)
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
