#!/usr/bin/env python3
"""Turn bin/score_patch.sh output into "TASK_ID PASS/FAIL" lines.

Usage:
    python3 score_log_parser.py scoring.log > results.log
    cat scoring.log | python3 score_log_parser.py -
    python3 score_log_parser.py scoring.log --json

Output is exactly the format results_csv_builder.py (queue 7)
expects: one "TASK_ID PASS" or "TASK_ID FAIL" line per scored
task, in first-appearance order, nothing else on stdout.
Warnings go to stderr. --json prints the parsed details instead,
including the reason for each result.

What a scoring log looks like here is modeled, not captured: no
score_patch.sh and no real scoring log were in the workspace for
this job, so the line shapes below come from the brief (final
lines include PASS or FAIL plus passed=N failed=M, vault_rc=K,
and "EMPTY PATCH") and are UNTESTED against the real script.
Check against one real log before trusting a batch. The parser
is deliberately tolerant about where fields sit:

- A task is named by a header line ("TASK_ID: x", "task=x",
  "=== x ===", "Scoring x") or on the verdict line itself
  ("x PASS passed=3 failed=0 vault_rc=0", "task=x FAIL ...").
- A verdict line carries PASS or FAIL as a whole uppercase word
  plus at least one of passed=, failed=, vault_rc=, or EMPTY
  PATCH. The marker requirement keeps test output that merely
  contains the word PASS from counting as a verdict. A bare
  "TASK_ID PASS" line also counts, since that is the output
  format and a log may already be in it.
- "EMPTY PATCH" with no verdict word is a FAIL for the current
  task, reason empty_patch. So are apply failures ("APPLY
  FAILED", "patch does not apply", "error: patch failed",
  "git apply" errors), reason apply_failure. If a verdict line
  follows for the same task, the two merge into one result.

Deciding PASS is fail-closed. PASS requires the PASS word and,
when present, failed=0 and vault_rc=0, and no empty-patch or
apply-failure marker. Any contradiction (PASS with failed>0,
PASS with vault_rc nonzero, FAIL with clean counts) resolves to
FAIL with a warning, because a scoring log that disagrees with
itself must not produce a pass. A task header with no verdict by
end of input is a warning and produces no line: unscored stays
unscored, matching results_csv_builder.py's blank vault_pass.
A repeated task with the same result keeps the first and warns;
with the opposite result it is an error, same as the builder.

Exit codes: 0 clean, 1 when output was written but warnings
occurred (contradictions, unscored tasks, verdicts with no task
id), 2 when nothing usable was parsed or the log contradicts
itself on a repeated task.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_VERDICT_RE = re.compile(r"\b(PASS|FAIL)\b")
_PASSED_RE = re.compile(r"\bpassed=(\d+)")
_FAILED_RE = re.compile(r"\bfailed=(\d+)")
_VAULT_RC_RE = re.compile(r"\bvault_rc=(-?\d+)")
_TASK_KV_RE = re.compile(r"\btask(?:_id)?=([^\s,;]+)")
_EMPTY_RE = re.compile(r"\bEMPTY PATCH\b")
_APPLY_FAIL_RES = (
    re.compile(r"\bAPPLY FAILED\b"),
    re.compile(r"\bpatch does not apply\b", re.IGNORECASE),
    re.compile(r"\berror: patch failed\b", re.IGNORECASE),
    re.compile(r"\bfailed to apply\b", re.IGNORECASE),
)
_HEADER_RES = (
    re.compile(r"^\s*TASK(?:_ID)?[:=]\s*(\S+)\s*$", re.IGNORECASE),
    re.compile(r"^\s*===+\s*(\S+)\s*===+\s*$"),
    re.compile(r"^\s*(?:scoring|score_patch\.sh)\s+(\S+)",
               re.IGNORECASE),
)
# First tokens that are never a task id on a verdict line.
_NOT_TASK = {"PASS", "FAIL", "EMPTY", "PATCH", "RESULT", "VAULT"}


def _clean_task(token):
    return token.strip("[]():,;\"'")


def _task_on_line(line, verdict_match):
    """Task id named on a verdict line, or None."""
    kv = _TASK_KV_RE.search(line)
    if kv:
        return _clean_task(kv.group(1))
    before = line[:verdict_match.start()].split()
    if before:
        candidate = _clean_task(before[-1])
        if candidate and candidate.upper() not in _NOT_TASK \
                and "=" not in candidate:
            return candidate
    return None


def parse_log(text):
    """(results, warnings) from scoring log text.

    results is a list of dicts in first-appearance order: task,
    passed (bool), reason (pass, fail, empty_patch,
    apply_failure, contradiction), and the parsed counts when
    present. Raises ValueError when a repeated task contradicts
    its first result.
    """
    results = {}
    order = []
    warnings = []
    current_task = None
    pending_reason = None  # empty_patch or apply_failure, pre-verdict
    header_line = {}

    def record(task, passed, reason, counts, number):
        if task in results:
            if results[task]["passed"] == passed:
                warnings.append(
                    f"line {number}: duplicate task {task!r}, same "
                    "result, kept the first")
                return
            raise ValueError(
                f"line {number}: task {task!r} contradicts its "
                "earlier result")
        entry = {"task": task, "passed": passed, "reason": reason}
        entry.update(counts)
        results[task] = entry
        order.append(task)

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        header = None
        for pattern in _HEADER_RES:
            match = pattern.match(line)
            if match:
                header = _clean_task(match.group(1))
                break
        if header:
            if current_task and current_task not in results \
                    and pending_reason is None:
                warnings.append(
                    f"task {current_task!r} (line "
                    f"{header_line[current_task]}) has no verdict; "
                    "left unscored")
            elif current_task and pending_reason \
                    and current_task not in results:
                record(current_task, False, pending_reason, {},
                       number)
            current_task = header
            pending_reason = None
            header_line.setdefault(header, number)
            continue

        empty = bool(_EMPTY_RE.search(line))
        apply_fail = any(p.search(line) for p in _APPLY_FAIL_RES)
        verdict = _VERDICT_RE.search(line)
        counts = {}
        for key, pattern in (("passed_count", _PASSED_RE),
                             ("failed_count", _FAILED_RE),
                             ("vault_rc", _VAULT_RC_RE)):
            match = pattern.search(line)
            if match:
                counts[key] = int(match.group(1))
        has_marker = bool(counts) or empty
        bare = bool(re.match(r"^\S+\s+(PASS|FAIL)\s*$", line))

        if verdict and (has_marker or bare):
            task = _task_on_line(line, verdict) or current_task
            if task is None:
                warnings.append(
                    f"line {number}: verdict with no task id, "
                    f"skipped: {raw!r}")
                continue
            word_pass = verdict.group(1) == "PASS"
            marker_reason = ("empty_patch" if empty or
                             pending_reason == "empty_patch" else
                             "apply_failure" if apply_fail or
                             pending_reason == "apply_failure"
                             else None)
            contradictions = []
            if word_pass and counts.get("failed_count", 0) > 0:
                contradictions.append(
                    f"PASS but failed={counts['failed_count']}")
            if word_pass and counts.get("vault_rc", 0) != 0:
                contradictions.append(
                    f"PASS but vault_rc={counts['vault_rc']}")
            if word_pass and marker_reason:
                contradictions.append(f"PASS but {marker_reason}")
            if not word_pass and counts.get("failed_count") == 0 \
                    and counts.get("vault_rc") == 0 \
                    and counts.get("passed_count", 0) > 0 \
                    and not marker_reason:
                contradictions.append(
                    "FAIL but counts are clean "
                    f"(passed={counts['passed_count']} failed=0 "
                    "vault_rc=0)")
            passed = word_pass and not contradictions
            if contradictions:
                warnings.append(
                    f"line {number}: task {task!r}: "
                    + "; ".join(contradictions)
                    + "; recorded as FAIL")
                reason = marker_reason or "contradiction"
            elif passed:
                reason = "pass"
            else:
                reason = marker_reason or "fail"
            record(task, passed, reason, counts, number)
            if task == current_task:
                pending_reason = None
            continue

        if empty or apply_fail:
            task_match = _TASK_KV_RE.search(line)
            task = (_clean_task(task_match.group(1))
                    if task_match else current_task)
            reason = "empty_patch" if empty else "apply_failure"
            if task is None:
                warnings.append(
                    f"line {number}: {reason} with no task id, "
                    f"skipped: {raw!r}")
            elif task == current_task:
                # Hold it: a verdict line may follow and merge.
                pending_reason = reason
            else:
                record(task, False, reason, counts, number)
            continue
        # Anything else is ordinary scoring chatter.

    if current_task and current_task not in results:
        if pending_reason:
            record(current_task, False, pending_reason, {},
                   len(text.splitlines()))
        else:
            warnings.append(
                f"task {current_task!r} (line "
                f"{header_line[current_task]}) has no verdict; "
                "left unscored")
    return [results[task] for task in order], warnings


def format_results(results):
    return "".join(
        f"{entry['task']} {'PASS' if entry['passed'] else 'FAIL'}\n"
        for entry in results)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Parse bin/score_patch.sh output into "
                    "'TASK_ID PASS/FAIL' lines for "
                    "results_csv_builder.py.")
    parser.add_argument("log", help="scoring log file, or - for "
                                    "stdin")
    parser.add_argument("--json", action="store_true",
                        help="print parsed details as JSON instead")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.log == "-" else \
            Path(args.log).read_text(encoding="utf-8")
    except OSError as error:
        print(f"error: can't read {args.log}: {error}",
              file=sys.stderr)
        return 2
    try:
        results, warnings = parse_log(text)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not results:
        print("error: no scored tasks found in the log",
              file=sys.stderr)
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(results, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_results(results))
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    passes = sum(entry["passed"] for entry in results)
    print(f"parsed {len(results)} tasks: {passes} pass, "
          f"{len(results) - passes} fail", file=sys.stderr)
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
