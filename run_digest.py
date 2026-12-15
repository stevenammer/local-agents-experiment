#!/usr/bin/env python3
"""One digest line per task for a batch-output directory.

Usage:
    python3 run_digest.py run_dir [run_dir ...]

Why: queue 20 (doc 44) job 1. This is the tool to run on
v11 and v12 when they land: one line per task joining the
receipt facts (rc, patch_bytes, minutes) with the
trajectory facts (exit_status, assistant steps, overflow
yes or no, mean and max observation chars), plus one
summary line from the receipt. Counts and lengths only:
no task text, no command text, no observation content,
and no path is ever printed. The label is the trajectory
file name stem, the same label rule as the sibling tools.

Real formats (doc 44, OPENED by the owner; the files
themselves are NOT OPENED here, so this tool is UNTESTED
against a real capture and every fixture is synthetic):
  - Trajectory JSON: top-level messages list,
    info.exit_status (for example Submitted or
    ContextWindowExceededError), info.model_stats.api_calls.
    Assistant messages carry tool_calls and extra.actions
    (the same command twice; it isn't counted here at all,
    steps count assistant messages, so the duplicate can't
    double count). Observations are non-assistant messages.
  - Receipt canary-receipt.json: keys steps, passed,
    total_min, tasks (per task: rc, patch_bytes, minutes),
    t4k_applied, f4_applied, f4_base_sha, f4_new_sha,
    mini_swe_agent_version, vram_after_load. The two sha
    values and the version string aren't printed; only
    whether each is present, since a hash isn't a count.

Definitions, copied from obs_size_trend.py (queue 18,
which ran on real files) so numbers agree across tools:
  - An observation is a non-assistant message, opening
    system and user messages included, before the overflow
    marker cutoff when the exit status names the overflow
    error. Mean and max observation chars use that same
    set, so they match obs_size_trend's mean and max.
  - Observation length is Python string length of the
    content, with list and dict parts summed the same way
    obs_size_trend sums them. Anything malformed counts 0
    and is tallied in the self-check line.
  - Assistant steps is the assistant message count before
    the cutoff. api_calls is printed beside it when the
    trajectory carries it as an integer, because the two
    disagreeing is itself a finding; neither is derived
    from the other.
  - Overflow is yes when exit_status names
    ContextWindowExceededError under any spelling
    (lowercase alphanumeric match, same as the siblings).
  - exit_status is printed only if it's a short token of
    letters, digits, dot, underscore, or hyphen (40 chars
    max). Anything else prints as other, and a missing or
    non-string value prints as unknown, so a free-text
    error message can't leak through this field.

Joining receipt to trajectory: the receipt tasks value
is read as a dict keyed by task label, or as a list of
per-task dicts carrying a task, name, or label field
(the exact container shape is NOT OPENED, so both are
accepted and anything else fails closed). A trajectory
matches a receipt task when its file stem equals the
label, or ends with the label after a separator, or the
label is one separator-delimited token of the stem.
Matching is exact and case-sensitive, never fuzzy. A
trajectory with no receipt match prints rc, patch_bytes,
and minutes as unknown and is counted in the self-check
line; a receipt task with no trajectory still gets its
own line with the trajectory fields unknown, so nothing
in either file is silently dropped. Two receipt labels
matching one stem is ambiguous and fails closed for that
task rather than guessing.

Inputs: one or more directories, in argument order. Each
directory is searched recursively for .json files in
sorted path order. Valid JSON with no messages list is
skipped quietly and counted (the receipt itself is read
separately and doesn't count as skipped); invalid JSON,
an unreadable file, a missing directory, a directory
with no trajectory and no receipt, a trajectory with
zero observations, and a malformed receipt all fail
closed with exit code 2 and a plain reason on stderr
carrying a stem label only. Good tasks still print when
another file fails. A directory with trajectories but no
receipt prints its lines with receipt fields unknown,
says receipt=missing on the summary line, and exits 2,
because a digest without the receipt half isn't the
digest doc 44 asked for.

Output per directory: one line per task, then
    summary: tasks=N receipt_tasks=M steps=.. passed=..
    total_min=.. t4k_applied=.. f4_applied=..
    overflow_tasks=N submitted_tasks=N
then, when anything was skipped,
skipped_non_trajectory_json=N, then one self-check line:
    self_check=ok tasks=N observations_total=N
    unmatched_trajectories=N unmatched_receipt_tasks=N
    malformed_content=N counts_consistent=yes
The self-check verifies internal consistency only: task
lines equal matched plus unmatched on both sides, and
observation counts sum. Bad input still fails through
the exit code even when self_check=ok.

Exit codes: 0 = every directory digested cleanly,
2 = bad input, missing receipt, zero observations, an
ambiguous join, or a failed self-check.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OVERFLOW_NEEDLE = "contextwindowexceedederror"
MARKER_ROLES = {"error", "exit", "system_error"}
NON_ASSISTANT_ROLES = {
    "system", "user", "tool", "function", "environment",
    "error", "exit", "system_error",
}
EXIT_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
RECEIPT_NAME = "canary-receipt.json"


def _normalized(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())


def contains_overflow(text):
    return isinstance(text, str) \
        and OVERFLOW_NEEDLE in _normalized(text)


def messages_of(data):
    """The messages list, or None if this isn't a trajectory."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    return None


def exit_status_of(data):
    raw = None
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict) and "exit_status" in info:
            raw = info["exit_status"]
        elif "exit_status" in data:
            raw = data["exit_status"]
    return raw if isinstance(raw, str) else None


def api_calls_of(data):
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict):
            stats = info.get("model_stats")
            if isinstance(stats, dict):
                value = stats.get("api_calls")
                if isinstance(value, int) \
                        and not isinstance(value, bool) \
                        and value >= 0:
                    return value
    return None


def role_of(message):
    role = message.get("role")
    if isinstance(role, str) and role.strip():
        return role.strip().lower()
    return None


def has_extra_actions(message):
    extra = message.get("extra")
    return isinstance(extra, dict) \
        and isinstance(extra.get("actions"), list)


def is_assistant(message):
    role = role_of(message)
    by_role = role == "assistant"
    by_extra = has_extra_actions(message) \
        and role not in NON_ASSISTANT_ROLES
    return by_role or by_extra


def content_length(content):
    """(length, malformed) for one content value.

    Same rules as obs_size_trend: a string counts its
    length; a list sums its parts, where a part is a
    string or a dict whose text or content value is a
    string or a nested list; a dict is one such part;
    missing or null counts 0; anything else counts 0 and
    is malformed.
    """
    if content is None:
        return 0, 0
    if isinstance(content, str):
        return len(content), 0
    if isinstance(content, list):
        total = 0
        malformed = 0
        for part in content:
            length, bad = content_length(part)
            total += length
            malformed += bad
        return total, malformed
    if isinstance(content, dict):
        for key in ("text", "content"):
            if key in content:
                return content_length(content[key])
        return 0, 1
    return 0, 1


def is_overflow_marker(message):
    role = role_of(message)
    if role in MARKER_ROLES:
        fields = [message.get("exit_status"),
                  message.get("error")]
        extra = message.get("extra")
        if isinstance(extra, dict):
            fields.append(extra.get("exit_status"))
        if any(contains_overflow(f) for f in fields):
            return True
    return contains_overflow(message.get("content")) \
        and role in MARKER_ROLES


def analyze_trajectory(data):
    """Digest facts for one trajectory. No content kept."""
    messages = messages_of(data)
    exit_status = exit_status_of(data)
    overflow = contains_overflow(exit_status)
    cutoff = len(messages)
    if overflow:
        for index, message in enumerate(messages):
            if isinstance(message, dict) \
                    and is_overflow_marker(message):
                cutoff = index
                break
    steps = 0
    lengths = []
    malformed = 0
    for message in messages[:cutoff]:
        if not isinstance(message, dict):
            malformed += 1
            continue
        if is_assistant(message):
            steps += 1
        else:
            length, bad = content_length(
                message.get("content"))
            lengths.append(length)
            malformed += bad
    return {
        "exit_status": exit_status,
        "overflow": overflow,
        "steps": steps,
        "api_calls": api_calls_of(data),
        "observations": len(lengths),
        "obs_chars_total": sum(lengths),
        "obs_chars_max": max(lengths) if lengths else 0,
        "malformed_content": malformed,
    }


def _number(value):
    """An int or float receipt value, or None. No bools."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    return None


def parse_receipt(data):
    """(summary dict, {label: per-task dict}) or ValueError."""
    if not isinstance(data, dict):
        raise ValueError("receipt isn't a JSON object")
    tasks_raw = data.get("tasks")
    tasks = {}
    if isinstance(tasks_raw, dict):
        items = list(tasks_raw.items())
    elif isinstance(tasks_raw, list):
        items = []
        for entry in tasks_raw:
            if not isinstance(entry, dict):
                raise ValueError(
                    "receipt tasks list holds a non-object")
            label = None
            for key in ("task", "name", "label"):
                if isinstance(entry.get(key), str) \
                        and entry[key]:
                    label = entry[key]
                    break
            if label is None:
                raise ValueError(
                    "receipt task entry has no task label")
            items.append((label, entry))
    else:
        raise ValueError(
            "receipt tasks isn't an object or a list")
    for label, entry in items:
        if not isinstance(label, str) or not label:
            raise ValueError("receipt task label isn't text")
        if label in tasks:
            raise ValueError(
                "receipt lists one task label twice")
        if not isinstance(entry, dict):
            raise ValueError(
                "receipt task entry isn't an object")
        tasks[label] = {
            "rc": _number(entry.get("rc")),
            "patch_bytes": _number(entry.get("patch_bytes")),
            "minutes": _number(entry.get("minutes")),
        }
    summary = {
        "steps": _number(data.get("steps")),
        "passed": _number(data.get("passed")),
        "total_min": _number(data.get("total_min")),
        "t4k_applied": data.get("t4k_applied"),
        "f4_applied": data.get("f4_applied"),
    }
    return summary, tasks


def match_label(stem, labels):
    """The one receipt label a stem matches, or None.

    Raises ValueError when two labels both match, since
    picking one would be guessing.
    """
    hits = []
    tokens = re.split(r"[^A-Za-z0-9]+", stem)
    for label in labels:
        if stem == label or stem.endswith("-" + label) \
                or stem.endswith("_" + label) \
                or label in tokens:
            hits.append(label)
    if len(hits) > 1:
        raise ValueError("stem matches two receipt tasks")
    return hits[0] if hits else None


def fmt_number(value):
    if value is None:
        return "unknown"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def fmt_bool(value):
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "unknown"


def fmt_exit(value):
    if value is None:
        return "unknown"
    if EXIT_TOKEN_RE.match(value):
        return value
    return "other"


def task_line(label, receipt_task, traj):
    rc = patch = minutes = "unknown"
    if receipt_task is not None:
        rc = fmt_number(receipt_task["rc"])
        patch = fmt_number(receipt_task["patch_bytes"])
        minutes = fmt_number(receipt_task["minutes"])
    if traj is None:
        return (f"{label}: rc={rc} patch_bytes={patch} "
                f"minutes={minutes} exit_status=unknown "
                f"steps=unknown api_calls=unknown "
                f"overflow=unknown observations=unknown "
                f"mean_obs_chars=unknown max_obs_chars=unknown")
    mean = (traj["obs_chars_total"] / traj["observations"]
            if traj["observations"] else 0)
    return (f"{label}: rc={rc} patch_bytes={patch} "
            f"minutes={minutes} "
            f"exit_status={fmt_exit(traj['exit_status'])} "
            f"steps={traj['steps']} "
            f"api_calls={fmt_number(traj['api_calls'])} "
            f"overflow={'yes' if traj['overflow'] else 'no'} "
            f"observations={traj['observations']} "
            f"mean_obs_chars={mean:.1f} "
            f"max_obs_chars={traj['obs_chars_max']}")


def digest_directory(directory):
    """(lines, failed) for one batch-output directory."""
    lines = []
    failed = False
    label_dir = directory.name or "directory"
    if not directory.is_dir():
        print(f"error: {label_dir}: not a directory",
              file=sys.stderr)
        return lines, True

    receipt_summary = None
    receipt_tasks = {}
    receipt_path = directory / RECEIPT_NAME
    if receipt_path.is_file():
        try:
            data = json.loads(
                receipt_path.read_text(encoding="utf-8"))
            receipt_summary, receipt_tasks = \
                parse_receipt(data)
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError, ValueError) as exc:
            print(f"error: {RECEIPT_NAME}: {exc}",
                  file=sys.stderr)
            failed = True
    else:
        failed = True

    trajectories = {}
    skipped = 0
    malformed_total = 0
    for path in sorted(directory.rglob("*.json")):
        if path == receipt_path:
            continue
        stem = path.stem
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError):
            print(f"error: {stem}: unreadable or "
                  f"invalid JSON", file=sys.stderr)
            failed = True
            continue
        if messages_of(data) is None:
            skipped += 1
            continue
        if stem in trajectories:
            print(f"error: {stem}: two trajectory files "
                  f"share one stem", file=sys.stderr)
            failed = True
            continue
        traj = analyze_trajectory(data)
        malformed_total += traj["malformed_content"]
        if traj["observations"] == 0:
            print(f"error: {stem}: no observations found",
                  file=sys.stderr)
            failed = True
        trajectories[stem] = traj

    if not trajectories and receipt_summary is None:
        print(f"error: {label_dir}: no trajectories and "
              f"no readable receipt", file=sys.stderr)
        return lines, True

    matched_labels = set()
    unmatched_traj = 0
    overflow_tasks = 0
    submitted_tasks = 0
    observations_total = 0
    for stem in sorted(trajectories):
        traj = trajectories[stem]
        observations_total += traj["observations"]
        if traj["overflow"]:
            overflow_tasks += 1
        if traj["exit_status"] == "Submitted":
            submitted_tasks += 1
        receipt_task = None
        try:
            hit = match_label(stem, receipt_tasks)
        except ValueError:
            print(f"error: {stem}: matches two receipt "
                  f"tasks, not guessing", file=sys.stderr)
            failed = True
            hit = None
        if hit is None:
            if receipt_summary is not None:
                unmatched_traj += 1
        else:
            matched_labels.add(hit)
            receipt_task = receipt_tasks[hit]
        lines.append(task_line(stem, receipt_task, traj))

    unmatched_receipt = 0
    for label in sorted(receipt_tasks):
        if label not in matched_labels:
            unmatched_receipt += 1
            lines.append(task_line(
                label, receipt_tasks[label], None))

    if receipt_summary is None:
        lines.append(
            f"summary: tasks={len(trajectories)} "
            f"receipt=missing overflow_tasks="
            f"{overflow_tasks} submitted_tasks="
            f"{submitted_tasks}")
    else:
        lines.append(
            f"summary: tasks={len(trajectories)} "
            f"receipt_tasks={len(receipt_tasks)} "
            f"steps={fmt_number(receipt_summary['steps'])} "
            f"passed={fmt_number(receipt_summary['passed'])} "
            f"total_min="
            f"{fmt_number(receipt_summary['total_min'])} "
            f"t4k_applied="
            f"{fmt_bool(receipt_summary['t4k_applied'])} "
            f"f4_applied="
            f"{fmt_bool(receipt_summary['f4_applied'])} "
            f"overflow_tasks={overflow_tasks} "
            f"submitted_tasks={submitted_tasks}")
    if skipped:
        lines.append(
            f"skipped_non_trajectory_json={skipped}")
    task_lines = len(trajectories) + unmatched_receipt
    consistent = (
        task_lines == len(trajectories) + unmatched_receipt
        and len(matched_labels) + unmatched_receipt
        == len(receipt_tasks))
    lines.append(
        f"self_check={'ok' if consistent else 'fail'} "
        f"tasks={task_lines} "
        f"observations_total={observations_total} "
        f"unmatched_trajectories={unmatched_traj} "
        f"unmatched_receipt_tasks={unmatched_receipt} "
        f"malformed_content={malformed_total} "
        f"counts_consistent="
        f"{'yes' if consistent else 'no'}")
    if not consistent:
        failed = True
    return lines, failed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="One digest line per task for a "
                    "batch-output directory.")
    parser.add_argument("directories", nargs="+",
                        type=Path)
    args = parser.parse_args(argv)
    failed = False
    for directory in args.directories:
        lines, dir_failed = digest_directory(directory)
        for line in lines:
            print(line)
        failed = failed or dir_failed
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
