#!/usr/bin/env python3
"""Build the results CSV that report_fill.py expects.

Usage:
    python3 results_csv_builder.py --log scoring.log \
        --trajectories trajectories/ --arm K -o results.csv
    python3 results_csv_builder.py --log scoring-a.log \
        --trajectories trajectories-a/ --arm A -o results.csv --append

One run builds rows for one arm, because the scoring log lines
("TASK_ID PASS" or "TASK_ID FAIL") don't name an arm. The arm
defaults to K, the local arm in report_fill.py's naming, and
--append adds a second arm's rows to a CSV that already exists,
so the pair report_fill.py wants can be built in two runs.
Appending refuses a task and arm pair that's already in the file,
because report_fill.py rejects duplicates.

The CSV columns are exactly report_fill.py's required columns:

    task,arm,vault_pass,tokens

vault_pass is "pass" or "fail" from the log, or blank when a
trajectory has no log line. Blank means not scored, which is how
report_fill.py reads it. tokens is the trajectory's total from
traj_tokens.py's summarize() when every assistant step reported
usage, or blank when it didn't. Blank means missing there too,
and report_fill.py treats it as a can't tell trigger, not a zero.
A partial usage total is left blank on purpose: writing it would
understate the run, and the CSV has no way to flag it as partial.

Trajectory files are the *.json files under --trajectories,
searched recursively. A file's task id is info.instance_id or
info.task_id inside it when either is a non-empty string, else
the file name with .json and a trailing .traj stripped, so
"t1.traj.json" is task "t1". That naming is a convention of this
tool, UNTESTED against a real run's output directory. Check it
against one real directory before trusting a built CSV.

traj_tokens.py is imported by path, never copied. It's looked
for at --traj-tokens-path (a file, or a directory holding it),
then next to this file, then in ../../night-queue5/out relative
to this file, which is where it lives in this workspace. If it
can't be found the run fails, unless --no-tokens says to leave
every tokens cell blank on purpose.

Exit codes: 0 when the CSV is complete, 1 when it's written but
something's incomplete or was skipped (each case is a warning on
stderr), and 2 when no CSV is written because an input can't be
read, the log contradicts itself, two trajectories claim one
task, or an append would duplicate a row. Malformed log lines
are warnings by default and errors under --strict. Blank lines
and lines starting with # in the log are ignored.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import json
import sys
from pathlib import Path

COLUMNS = ("task", "arm", "vault_pass", "tokens")


def parse_log(text):
    """Scoring log text to ({task: True/False}, warnings).

    Task order is first appearance order. A repeated task with
    the same result is a warning and keeps the first line. A
    repeated task with the opposite result raises ValueError,
    because there's no honest way to pick one.
    """
    results = {}
    first_line = {}
    warnings = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or parts[1].upper() not in ("PASS", "FAIL"):
            warnings.append(
                f"log line {number}: malformed, skipped: {raw!r} "
                "(want 'TASK_ID PASS' or 'TASK_ID FAIL')")
            continue
        task, passed = parts[0], parts[1].upper() == "PASS"
        if task in results:
            if results[task] == passed:
                warnings.append(
                    f"log line {number}: duplicate task {task!r}, "
                    f"same result as line {first_line[task]}, "
                    "kept the first")
                continue
            raise ValueError(
                f"log line {number}: task {task!r} contradicts "
                f"line {first_line[task]} "
                f"({'pass' if results[task] else 'fail'} there, "
                f"{'pass' if passed else 'fail'} here)")
        results[task] = passed
        first_line[task] = number
    return results, warnings


def load_traj_tokens(explicit_path=None):
    """Import traj_tokens.py by path and return the module."""
    here = Path(__file__).resolve().parent
    candidates = []
    if explicit_path:
        # An explicit path that doesn't resolve is an error, not
        # a reason to silently use some other copy.
        given = Path(explicit_path)
        candidates.append(given / "traj_tokens.py"
                          if given.is_dir() else given)
    else:
        candidates += [here / "traj_tokens.py",
                       here / "../../night-queue5/out/traj_tokens.py"]
    for candidate in candidates:
        path = candidate.resolve()
        if path.is_file():
            spec = importlib.util.spec_from_file_location(
                "traj_tokens", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if not callable(getattr(module, "summarize", None)):
                raise ImportError(
                    f"{path} has no summarize() function, so it "
                    "isn't the traj_tokens.py this tool expects")
            return module
    searched = ", ".join(str(c.resolve()) for c in candidates)
    raise ImportError(
        f"can't find traj_tokens.py; searched: {searched}. Pass "
        "--traj-tokens-path, or --no-tokens to leave tokens blank")


def _task_id(path, data):
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict):
            for key in ("instance_id", "task_id"):
                value = info.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    name = path.name[:-len(".json")]
    if name.endswith(".traj"):
        name = name[:-len(".traj")]
    return name


def _tokens_for(task, path, data, summarize):
    """(tokens or None, warning or None) for one trajectory."""
    try:
        summary = summarize(data)
    except ValueError as error:
        return None, (f"task {task!r}: {path} has unusable usage "
                      f"data ({error}), tokens left blank")
    steps = summary["assistant_steps"]
    reported = summary["steps_with_usage"]
    if steps == 0:
        return None, (f"task {task!r}: {path} has no assistant "
                      "messages, tokens left blank")
    if reported == 0:
        return None, (f"task {task!r}: {path} carries no usage "
                      "data, tokens left blank")
    if reported < steps:
        return None, (f"task {task!r}: {path} reported usage for "
                      f"only {reported} of {steps} assistant "
                      "steps, so its total would be partial and "
                      "tokens are left blank")
    return summary["total_tokens"], None


def collect_trajectories(directory, summarize):
    """({task: tokens or None}, warnings) for a trajectories dir.

    summarize is traj_tokens.summarize, passed in so tests can
    stub it without depending on files outside this folder. Pass
    None to skip token filling entirely. Two files claiming one
    task raise ValueError, since there's no honest way to pick
    which run's tokens count.
    """
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"trajectories directory not found: {root}")
    tokens = {}
    seen_at = {}
    warnings = []
    for path in sorted(root.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            task = _task_id(path, None)
            warnings.append(
                f"task {task!r}: can't read {path} ({error}), "
                "tokens left blank")
            data = None
            value = None
        else:
            task = _task_id(path, data)
            if summarize is None:
                value = None
            else:
                value, warning = _tokens_for(
                    task, path, data, summarize)
                if warning:
                    warnings.append(warning)
        if task in tokens:
            raise ValueError(
                f"two trajectories claim task {task!r}: "
                f"{seen_at[task]} and {path}; keep one run per "
                "task in the directory")
        tokens[task] = value
        seen_at[task] = path
    return tokens, warnings


def build_rows(log_results, traj_tokens, arm):
    """(rows, warnings) joining log results with trajectory tokens.

    Rows follow log order, then trajectory-only tasks in sorted
    order. traj_tokens may be None when no trajectories were
    given, which leaves every tokens cell blank.
    """
    if not arm or not arm.strip():
        raise ValueError("arm must be a non-empty name")
    arm = arm.strip()
    traj_tokens = traj_tokens or {}
    rows = []
    warnings = []
    for task, passed in log_results.items():
        value = traj_tokens.get(task)
        if task not in traj_tokens:
            warnings.append(
                f"task {task!r} is in the log but has no "
                "trajectory, tokens left blank")
        rows.append({"task": task, "arm": arm,
                     "vault_pass": "pass" if passed else "fail",
                     "tokens": "" if value is None else value})
    for task in sorted(set(traj_tokens) - set(log_results)):
        warnings.append(
            f"task {task!r} has a trajectory but no log line, "
            "vault_pass left blank")
        value = traj_tokens[task]
        rows.append({"task": task, "arm": arm, "vault_pass": "",
                     "tokens": "" if value is None else value})
    return rows, warnings


def rows_to_csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS,
                            lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _existing_pairs(path):
    """(task, arm) pairs already in a CSV we're appending to."""
    text = path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    header = [name.strip().lower() if name else ""
              for name in (reader.fieldnames or [])]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(
            f"{path} can't be appended to: its header is missing "
            f"columns: {', '.join(missing)}")
    pairs = set()
    for raw in reader:
        row = {(key.strip().lower() if key else ""):
               (value.strip() if isinstance(value, str) else value)
               for key, value in raw.items() if key}
        if row.get("task"):
            pairs.add((row["task"], row.get("arm") or ""))
    return pairs


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a results CSV (task, arm, vault_pass, "
                    "tokens) for report_fill.py from a scoring "
                    "log and a trajectories directory.")
    parser.add_argument("--log",
                        help="scoring log with 'TASK_ID PASS' or "
                             "'TASK_ID FAIL' lines")
    parser.add_argument("--trajectories",
                        help="directory of trajectory .json files, "
                             "searched recursively")
    parser.add_argument("--arm", default="K",
                        help="arm name for these rows (default K; "
                             "report_fill.py's other arm is A)")
    parser.add_argument("-o", "--output",
                        help="write the CSV here instead of stdout")
    parser.add_argument("--append", action="store_true",
                        help="append rows to --output if it exists, "
                             "refusing duplicate task and arm pairs")
    parser.add_argument("--traj-tokens-path",
                        help="path to traj_tokens.py, or to the "
                             "directory holding it")
    parser.add_argument("--no-tokens", action="store_true",
                        help="don't fill tokens at all, and don't "
                             "look for traj_tokens.py")
    parser.add_argument("--strict", action="store_true",
                        help="treat malformed log lines as errors "
                             "instead of warnings")
    args = parser.parse_args(argv)

    if not args.log and not args.trajectories:
        print("error: pass --log, --trajectories, or both",
              file=sys.stderr)
        return 2
    if args.append and not args.output:
        print("error: --append needs -o/--output", file=sys.stderr)
        return 2

    warnings = []
    try:
        log_results = {}
        if args.log:
            log_results, log_warnings = parse_log(
                Path(args.log).read_text(encoding="utf-8"))
            malformed = [w for w in log_warnings
                         if "malformed" in w]
            if args.strict and malformed:
                raise ValueError(
                    "malformed log lines under --strict: "
                    + "; ".join(malformed))
            warnings += log_warnings
        traj_tokens = None
        if args.trajectories:
            summarize = None
            if not args.no_tokens:
                summarize = load_traj_tokens(
                    args.traj_tokens_path).summarize
            traj_tokens, traj_warnings = collect_trajectories(
                args.trajectories, summarize)
            warnings += traj_warnings
            if args.no_tokens:
                warnings.append(
                    "--no-tokens was passed, so every tokens "
                    "cell is blank")
        rows, row_warnings = build_rows(
            log_results, traj_tokens, args.arm)
        warnings += row_warnings
        if not rows:
            raise ValueError(
                "no tasks found in the log or the trajectories "
                "directory, so there's nothing to write")
        output_path = Path(args.output) if args.output else None
        appending = bool(args.append and output_path
                         and output_path.is_file()
                         and output_path.stat().st_size)
        if appending:
            pairs = _existing_pairs(output_path)
            duplicates = [f"{r['task']}/{r['arm']}" for r in rows
                          if (r["task"], r["arm"]) in pairs]
            if duplicates:
                raise ValueError(
                    f"{output_path} already has rows for: "
                    + ", ".join(duplicates))
    except (OSError, ValueError, ImportError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    text = rows_to_csv(rows)
    if appending:
        text = text.split("\n", 1)[1]  # Drop the repeated header.
    try:
        if output_path:
            with output_path.open(
                    "a" if appending else "w",
                    encoding="utf-8", newline="") as handle:
                handle.write(text)
        else:
            sys.stdout.write(text)
    except OSError as error:
        print(f"error: can't write output: {error}", file=sys.stderr)
        return 2

    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    passes = sum(r["vault_pass"] == "pass" for r in rows)
    fails = sum(r["vault_pass"] == "fail" for r in rows)
    unscored = sum(r["vault_pass"] == "" for r in rows)
    missing = sum(r["tokens"] == "" for r in rows)
    where = str(output_path) if output_path else "stdout"
    print(f"wrote {len(rows)} rows for arm {rows[0]['arm']} to "
          f"{where}: {passes} pass, {fails} fail, {unscored} "
          f"unscored, {missing} missing token counts",
          file=sys.stderr)
    return 1 if warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
