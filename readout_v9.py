#!/usr/bin/env python3
"""Read v9 against the pre-declared F4 readout plan, exactly.

Usage:
    python3 readout_v9.py v5.json v8.json v9.json must_edit.json
    python3 readout_v9.py v5.json v8.json v9.json must_edit.json --json

Each score file is a per-run list of records with task,
vault_rc, patch_bytes, and exit_code: a bare JSON list, a JSON
object with a "results" or "scores" list, or JSON lines. The
object form may also carry a top-level "minutes" number for the
run. Records may optionally carry overflow / timeout / submitted
booleans and a per-record minutes number; harm lines that need
fields the input does not carry are reported as unknown, never
as zero. vault_rc 0 is a vault pass. A clean-submit-empty is
exit_code 0 with patch_bytes 0 (the exit code is the submit
proxy this input affords; see the caveats in the output).
exit_code null means no submit was recorded.

The must-edit verdict file is must_edit_checker.py --json output
({"trajectories": [...]}) or a list of verdict records, in
T1..T6 order, or records carrying a task T-label. Only the three
secondary readouts are read: diff_stat_before_submit,
last_stat_non_test, patch_non_test, each yes / no / unknown.

Plan, fixed before v9 (F4_READOUT_PLAN.md, queue 12; the v5
clean-submit-empty count was filled in doc 37: 2, on T3 and T5,
matching v8). Baselines: v5 2/6 vault pass (T1, T6), v8 1/6
(T6), clean-submit-empty 2 in each. The baseline is the range
1/6 to 2/6, not a point; a one-task move is known repeat wobble.

  A: clean-submit-empty falls to 0 and vault passes reach 3/6
     or more. A screening signal that earns a repeat, no more.
  B: clean-submit-empty down (0 or 1) and passes flat in 1/6..2/6.
  C: clean-submit-empty unchanged at 2 and passes in 1/6..2/6.
  Anything else is a named unclassified outcome, reported as it
  is. In particular passes at 3/6+ with empties unchanged is
  not A, empties down only to 1 with passes up is not A, and
  passes at 0/6 is not B or C.

If the inputs do not match the plan's fixed shape -- tasks are
not exactly T1..T6 in each run, a needed field is missing or
not a whole number, the v5/v8 baselines differ from the fixed
ones above, or the must-edit file does not cover six tasks --
the plan does not apply: the tool prints "plan not applicable:
<reason>" and exits 2 rather than improvising a readout. Raw
input values are never echoed, so a real task id in the input
cannot leak into the output; only T-labels are printed.

Exit codes: 0 = readout printed (any outcome, including
unclassified), 2 = plan not applicable / malformed input.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TASKS = [f"T{i}" for i in range(1, 7)]
# Fixed baselines from the plan and doc 37. A run that does not
# match these is not the comparison the plan was written for.
BASELINE_PASS = {"v5": {"T1", "T6"}, "v8": {"T6"}}
BASELINE_EMPTY = {"v5": {"T3", "T5"}, "v8": {"T3", "T5"}}
BASELINE_MINUTES = {"v5": 43, "v8": 51}
SECONDARY = ("diff_stat_before_submit", "last_stat_non_test",
             "patch_non_test")


class NotApplicable(Exception):
    """The plan does not apply to this input; reason is safe."""


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _load_text(path, what):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        raise NotApplicable(f"{what} file is unreadable")


def _parse_records(text, what):
    """(records, top-level minutes or None) from a score file."""
    try:
        data = json.loads(text)
    except ValueError:
        records = []
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except ValueError:
                raise NotApplicable(f"{what} is not valid JSON")
        return records, None
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        for key in ("results", "scores", "records"):
            if isinstance(data.get(key), list):
                minutes = data.get("minutes")
                if minutes is not None and not (
                        isinstance(minutes, (int, float))
                        and not isinstance(minutes, bool)
                        and minutes >= 0):
                    raise NotApplicable(
                        f"{what} minutes is not a usable number")
                return data[key], minutes
    raise NotApplicable(f"{what} has no record list")


def parse_run(text, what):
    """Validated {task: record} plus run minutes, or raise."""
    records, minutes = _parse_records(text, what)
    run = {}
    for record in records:
        if not isinstance(record, dict):
            raise NotApplicable(f"{what} has a non-object record")
        task = record.get("task")
        if task not in TASKS:
            raise NotApplicable(
                f"{what} tasks are not exactly T1..T6")
        if task in run:
            raise NotApplicable(f"{what} lists a task twice")
        vault_rc = record.get("vault_rc")
        patch_bytes = record.get("patch_bytes")
        exit_code = record.get("exit_code", "missing")
        if not _whole(vault_rc):
            raise NotApplicable(
                f"{what} has a missing or non-integer vault_rc")
        if not _whole(patch_bytes) or patch_bytes < 0:
            raise NotApplicable(
                f"{what} has a missing or invalid patch_bytes")
        if exit_code != "missing" and exit_code is not None \
                and not _whole(exit_code):
            raise NotApplicable(
                f"{what} has a non-integer exit_code")
        if exit_code == "missing":
            raise NotApplicable(f"{what} is missing exit_code")
        for flag in ("overflow", "timeout", "submitted"):
            if flag in record and not isinstance(record[flag], bool):
                raise NotApplicable(
                    f"{what} has a non-boolean {flag}")
        rec_minutes = record.get("minutes")
        if rec_minutes is not None and not (
                isinstance(rec_minutes, (int, float))
                and not isinstance(rec_minutes, bool)
                and rec_minutes >= 0):
            raise NotApplicable(
                f"{what} has an invalid minutes value")
        run[task] = record
    if set(run) != set(TASKS):
        raise NotApplicable(f"{what} tasks are not exactly T1..T6")
    if minutes is None and all("minutes" in r for r in run.values()):
        minutes = sum(r["minutes"] for r in run.values())
    return run, minutes


def parse_must_edit(text):
    """Secondary readout counts from a must-edit verdict file."""
    try:
        data = json.loads(text)
    except ValueError:
        raise NotApplicable("must-edit verdict file is not JSON")
    if isinstance(data, dict) \
            and isinstance(data.get("trajectories"), list):
        records = data["trajectories"]
    elif isinstance(data, list):
        records = data
    else:
        raise NotApplicable(
            "must-edit verdict file has no trajectory list")
    if len(records) != len(TASKS):
        raise NotApplicable(
            "must-edit verdict file does not cover six tasks")
    labeled = [r.get("task") if isinstance(r, dict) else None
               for r in records]
    if any(label is not None for label in labeled):
        if sorted(str(x) for x in labeled) != TASKS:
            raise NotApplicable(
                "must-edit verdict tasks are not exactly T1..T6")
        records = sorted(records, key=lambda r: r["task"])
    counts = {}
    for field in SECONDARY:
        tally = {"yes": 0, "no": 0, "unknown": 0}
        for record in records:
            if not isinstance(record, dict):
                raise NotApplicable(
                    "must-edit verdict has a non-object record")
            value = record.get(field)
            if value not in tally:
                raise NotApplicable(
                    f"must-edit verdict field {field} is not "
                    "yes/no/unknown")
            tally[value] += 1
        counts[field] = tally
    return counts


def _pass_set(run):
    return {t for t in TASKS if run[t]["vault_rc"] == 0}


def _clean_empty_set(run):
    return {t for t in TASKS
            if run[t]["patch_bytes"] == 0
            and run[t]["exit_code"] == 0}


def _empty_split(run):
    split = {"clean_submit_empty": [], "error_empty": [],
             "no_submit_empty": []}
    for task in TASKS:
        record = run[task]
        if record["patch_bytes"] != 0:
            continue
        if record["exit_code"] == 0:
            split["clean_submit_empty"].append(task)
        elif record["exit_code"] is None:
            split["no_submit_empty"].append(task)
        else:
            split["error_empty"].append(task)
    return split


def _harms(run, minutes):
    """Harm counts; None where the input cannot say."""
    def flag_count(flag):
        if not all(flag in run[t] for t in TASKS):
            return None
        return sum(1 for t in TASKS if run[t][flag])

    if all("submitted" in run[t] for t in TASKS):
        rc1_no_submit = sum(
            1 for t in TASKS
            if run[t]["exit_code"] == 1 and not run[t]["submitted"])
    else:
        rc1_no_submit = None
    return {
        "overflow": flag_count("overflow"),
        "timeout": flag_count("timeout"),
        "rc1_no_submit": rc1_no_submit,
        "wrong_patch": sum(
            1 for t in TASKS
            if run[t]["patch_bytes"] > 0
            and run[t]["vault_rc"] != 0),
        "minutes": minutes,
    }


def classify(passes, empties):
    """(outcome label, one-line meaning) per the fixed plan."""
    if empties == 0 and passes >= 3:
        return "A", ("clean-submit-empty down to 0 and vault "
                     "passes at 3/6 or more: screening signal, "
                     "earns a repeat of v9, nothing stronger")
    if empties < 2 and 1 <= passes <= 2:
        return "B", ("clean-submit-empty down and vault passes "
                     "flat inside 1/6..2/6: wobble on passes, "
                     "at best a weak signal on behavior")
    if empties == 2 and 1 <= passes <= 2:
        return "C", ("clean-submit-empty unchanged at 2 and "
                     "vault passes inside 1/6..2/6: no signal")
    if empties == 2 and passes >= 3:
        return "unclassified_pass_up_empty_unchanged", (
            "vault passes at 3/6 or more but clean-submit-empty "
            "unchanged: not outcome A, needs its own repeat")
    if empties == 1 and passes >= 3:
        return "unclassified_pass_up_empty_down_one", (
            "vault passes at 3/6 or more but clean-submit-empty "
            "fell only to 1, a one-cell move: not outcome A")
    if empties > 2:
        return "unclassified_empty_up", (
            "clean-submit-empty up from the baseline 2: harm "
            "shape, reported as it is")
    # Remaining: passes == 0 with empties at or below baseline.
    return "unclassified_pass_zero", (
        "vault passes at 0/6, below the 1/6..2/6 baseline range: "
        "harm shape, reported as it is")


def readout(runs, minutes, secondary):
    """The full readout dict. runs: {'v5': run, 'v8': run, ...}."""
    for name in ("v5", "v8"):
        if _pass_set(runs[name]) != BASELINE_PASS[name] \
                or _clean_empty_set(runs[name]) \
                != BASELINE_EMPTY[name]:
            raise NotApplicable(
                f"{name} does not match the plan's fixed "
                "baseline (vault pass set and clean-submit-empty "
                "set), so this is not the planned comparison")
    v9_pass = _pass_set(runs["v9"])
    v9_empty = _clean_empty_set(runs["v9"])
    outcome, meaning = classify(len(v9_pass), len(v9_empty))
    gained_vs_v5 = sorted(v9_pass - BASELINE_PASS["v5"])
    gained_vs_v8 = sorted(v9_pass - BASELINE_PASS["v8"])
    lost_t6 = "T6" not in v9_pass
    caveats = [
        "n=6 is screening: signals, not evidence",
        "baseline is the range 1/6 to 2/6 vault pass, not a "
        "point; a one-task move is known repeat wobble (v5 to v8)",
        "clean-submit-empty baseline is 2 in both v5 and v8 "
        "(T3, T5); comparator named, not picked after the fact",
        "clean-submit-empty here is exit_code 0 with an empty "
        "patch; the input carries no separate submit record, so "
        "exit_code is the proxy",
        "this tool does not verify the one-change config diff; "
        "if that diff was not run, this reads a config bundle, "
        "not one change",
        "T3..T6 are one repo's tasks per the plan, so six tasks "
        "are not six independent draws",
        "a gain on T1 alone is the weakest gain: T1 already "
        "flipped between exact repeats",
        "outcome A earns a repeat of v9 read against this same "
        "plan; it does not earn pooling v9 with v5/v8 or a claim "
        "about other tasks or models",
        "a wobble does not prove the block is useless; at n=6 a "
        "real one-task effect and noise look the same",
    ]
    if len(v9_empty) == 1:
        caveats.append(
            "clean-submit-empty fell only to 1: a one-cell move, "
            "the same size as the known repeat wobble")
    if lost_t6:
        caveats.append(
            "T6, which had a vault pass in both baselines, did "
            "not pass in v9; that offsets any gain elsewhere and "
            "is not netted away")
    if gained_vs_v8 == ["T1"]:
        caveats.append(
            "the only gain over v8 is T1, the task already seen "
            "flipping between exact repeats")
    strong = [t for t in gained_vs_v5 if t in ("T2", "T3", "T4", "T5")]
    if strong:
        caveats.append(
            "gain on " + ", ".join(strong) + ", which had no "
            "vault pass in either baseline: the screening-level "
            "gain that would mean something")
    if secondary["patch_non_test"]["yes"] == 0:
        caveats.append(
            "secondary readout: no v9 patch touched a non-test "
            "file, so the treatment was not delivered whatever "
            "the pass count did")
    return {
        "outcome": outcome,
        "meaning": meaning,
        "vault_pass": {
            name: {"count": len(_pass_set(runs[name])),
                   "tasks": sorted(_pass_set(runs[name]))}
            for name in ("v5", "v8", "v9")},
        "clean_submit_empty": {
            name: {"count": len(_clean_empty_set(runs[name])),
                   "tasks": sorted(_clean_empty_set(runs[name]))}
            for name in ("v5", "v8", "v9")},
        "empty_split": {name: _empty_split(runs[name])
                        for name in ("v5", "v8", "v9")},
        "patch_bytes": {
            name: {t: runs[name][t]["patch_bytes"] for t in TASKS}
            for name in ("v5", "v8", "v9")},
        "gained_vs_v5": gained_vs_v5,
        "gained_vs_v8": gained_vs_v8,
        "lost_t6": lost_t6,
        "secondary_must_edit_v9": secondary,
        "harms": {name: _harms(runs[name], minutes[name])
                  for name in ("v5", "v8", "v9")},
        "baseline_minutes_plan": BASELINE_MINUTES,
        "caveats": caveats,
    }


def _fmt_count(value):
    return "unknown (not in input)" if value is None else str(value)


def format_report(result):
    lines = [f"outcome: {result['outcome']}",
             f"meaning: {result['meaning']}"]
    for name in ("v5", "v8", "v9"):
        passes = result["vault_pass"][name]
        empty = result["clean_submit_empty"][name]
        lines.append(
            f"{name}: vault pass {passes['count']}/6 "
            f"({', '.join(passes['tasks']) or 'none'}); "
            f"clean-submit-empty {empty['count']}/6 "
            f"({', '.join(empty['tasks']) or 'none'})")
        split = result["empty_split"][name]
        lines.append(
            f"{name} empty split: error-empty "
            f"{len(split['error_empty'])} "
            f"({', '.join(split['error_empty']) or 'none'}), "
            f"no-submit-empty {len(split['no_submit_empty'])} "
            f"({', '.join(split['no_submit_empty']) or 'none'})")
    lines.append(
        "gained vs v5: "
        + (", ".join(result["gained_vs_v5"]) or "none")
        + "; gained vs v8: "
        + (", ".join(result["gained_vs_v8"]) or "none")
        + f"; lost T6: {'yes' if result['lost_t6'] else 'no'}")
    lines.append("patch bytes v9: " + ", ".join(
        f"{t}={result['patch_bytes']['v9'][t]}" for t in TASKS))
    for field in SECONDARY:
        tally = result["secondary_must_edit_v9"][field]
        lines.append(
            f"secondary {field}: yes={tally['yes']} "
            f"no={tally['no']} unknown={tally['unknown']} (of 6)")
    for name in ("v5", "v8", "v9"):
        harms = result["harms"][name]
        lines.append(
            f"harms {name}: overflow={_fmt_count(harms['overflow'])} "
            f"timeout={_fmt_count(harms['timeout'])} "
            f"rc1_no_submit={_fmt_count(harms['rc1_no_submit'])} "
            f"wrong_patch={harms['wrong_patch']} "
            f"minutes={_fmt_count(harms['minutes'])}")
    lines.append(
        "plan baseline minutes: v5=43 v8=51; a v9 far outside "
        "that range is a cost fact")
    lines.extend(f"caveat: {c}" for c in result["caveats"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Read v9 against the pre-declared F4 "
                    "readout plan exactly; no judgment beyond it.")
    parser.add_argument("v5", help="v5 score list file")
    parser.add_argument("v8", help="v8 score list file")
    parser.add_argument("v9", help="v9 score list file")
    parser.add_argument("must_edit",
                        help="must-edit checker verdict file for v9")
    parser.add_argument("--json", action="store_true",
                        help="print the readout as JSON")
    args = parser.parse_args(argv)
    try:
        runs, minutes = {}, {}
        for name in ("v5", "v8", "v9"):
            runs[name], minutes[name] = parse_run(
                _load_text(getattr(args, name), name), name)
        secondary = parse_must_edit(
            _load_text(args.must_edit, "must-edit"))
        result = readout(runs, minutes, secondary)
    except NotApplicable as error:
        if args.json:
            print(json.dumps(
                {"outcome": "plan_not_applicable",
                 "reason": str(error)}, indent=2))
        else:
            print(f"plan not applicable: {error}")
        return 2
    print(json.dumps(result, indent=2) if args.json
          else format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
