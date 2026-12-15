#!/usr/bin/env python3
"""Count test-not-found observations, counts only.

Usage:
    python3 test_not_found_probe.py run_dir [...]
    python3 test_not_found_probe.py traj.json [...]
    python3 test_not_found_probe.py \
        --phrase "no tests ran" --phrase "not found" \
        run_dir

Why: queue 20 (doc 44) job 6. If the agent keeps
running tests that don't exist, that's a shape worth
counting before anyone builds an arm on it. Per
trajectory this prints how many observations contain a
pytest "not found" style phrase, and the step of the
first one. It never prints the observation, the
command, or any task text: counts and one step number
only. The label is the file name stem, same rule as the
sibling tools.

Phrases: --phrase can repeat and replaces the defaults
entirely. The defaults are guesses, labeled as such in
the output header, because no real observation text is
OPENED here:
    "no tests ran", "ERROR: not found",
    "not found:", "no test files",
    "collected 0 items", "file or directory not found"
Matching is a case-insensitive substring test, nothing
smarter, so a phrase can match inside a longer word or
an unrelated sentence. That overcount risk is the
price of counts-only: this tool can't show its work
without printing content, so treat a nonzero count as
a reason to look by hand, not as proof the agent ran a
missing test. An observation matching several phrases
counts once in the matching total and once under each
phrase it matches, so phrase counts can sum above the
total; the self-check verifies that relationship
instead of pretending they partition.

Definitions, copied from the sibling tools so numbers
agree: a trajectory is JSON with a messages list
(doc 44, OPENED; real trajectories NOT OPENED here, so
UNTESTED against a real capture, fixtures synthetic).
An observation is a non-assistant message after the
first assistant message; opening system and user
messages are excluded and counted separately, because
a prompt that mentions a phrase isn't the agent hitting
it. The overflow marker cutoff applies when the exit
status names ContextWindowExceededError. Step means
assistant messages seen before the observation, so the
observation answering the first command is step 1.
Content text is gathered from string, list, and dict
parts the same way obs_size_trend gathers lengths;
malformed content contributes no text and is tallied
in the self-check. Assistant content and commands are
never searched: the agent typing a phrase isn't the
harness reporting it.

Inputs: files and directories mixed, argument order; a
directory is searched recursively for .json in sorted
path order. Valid JSON with no messages list is skipped
quietly and counted. Invalid JSON, an unreadable file,
a missing path, a trajectory with zero eligible
observations, every input skipped, and an empty phrase
all fail closed with exit 2 and a plain reason on
stderr carrying a stem label only. Good files still
print when another file fails. A trajectory with zero
matches isn't a failure; it prints matching=0 and
first_step=none.

Output: one phrases header line (the phrases are the
caller's own text or the labeled default guesses, never
task text), one line per task:
    label: observations=N opening_messages=M matching=K
    first_step=S|none phrase_counts=1:a,2:b,...
then skipped_non_trajectory_json=N when anything was
skipped, then a self-check line verifying per task that
matching can't exceed observations, each phrase count
can't exceed matching, and first_step is set exactly
when matching is above zero.

Exit codes: 0 = every trajectory read fine, 2 = bad
input, zero eligible observations, no trajectory read,
or a failed self-check.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

OVERFLOW_NEEDLE = "contextwindowexceedederror"
MARKER_ROLES = {"error", "exit", "system_error"}
NON_ASSISTANT_ROLES = {
    "system", "user", "tool", "function", "environment",
    "error", "exit", "system_error",
}
DEFAULT_PHRASES = [
    "no tests ran",
    "ERROR: not found",
    "not found:",
    "no test files",
    "collected 0 items",
    "file or directory not found",
]


def _normalized(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())


def contains_overflow(text):
    return isinstance(text, str) \
        and OVERFLOW_NEEDLE in _normalized(text)


def messages_of(data):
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


def content_text(content):
    """(text, malformed). Text is searched, never printed."""
    if content is None:
        return "", 0
    if isinstance(content, str):
        return content, 0
    if isinstance(content, list):
        parts = []
        malformed = 0
        for part in content:
            text, bad = content_text(part)
            parts.append(text)
            malformed += bad
        return "\n".join(parts), malformed
    if isinstance(content, dict):
        for key in ("text", "content"):
            if key in content:
                return content_text(content[key])
        return "", 1
    return "", 1


def is_overflow_marker(message):
    role = role_of(message)
    if role not in MARKER_ROLES:
        return False
    fields = [message.get("exit_status"),
              message.get("error")]
    extra = message.get("extra")
    if isinstance(extra, dict):
        fields.append(extra.get("exit_status"))
    if any(contains_overflow(f) for f in fields):
        return True
    text, _ = content_text(message.get("content"))
    return contains_overflow(text)


def analyze(data, phrases):
    lowered = [p.lower() for p in phrases]
    messages = messages_of(data)
    overflow = contains_overflow(exit_status_of(data))
    cutoff = len(messages)
    if overflow:
        for index, message in enumerate(messages):
            if isinstance(message, dict) \
                    and is_overflow_marker(message):
                cutoff = index
                break
    steps = 0
    seen_assistant = False
    observations = 0
    opening = 0
    matching = 0
    first_step = None
    phrase_counts = [0] * len(phrases)
    malformed = 0
    for message in messages[:cutoff]:
        if not isinstance(message, dict):
            malformed += 1
            continue
        if is_assistant(message):
            steps += 1
            seen_assistant = True
            continue
        if not seen_assistant:
            opening += 1
            continue
        observations += 1
        text, bad = content_text(message.get("content"))
        malformed += bad
        haystack = text.lower()
        hits = [i for i, phrase in enumerate(lowered)
                if phrase in haystack]
        if hits:
            matching += 1
            if first_step is None:
                first_step = steps
            for i in hits:
                phrase_counts[i] += 1
    return {
        "observations": observations,
        "opening_messages": opening,
        "matching": matching,
        "first_step": first_step,
        "phrase_counts": phrase_counts,
        "malformed_content": malformed,
    }


def expand_inputs(paths):
    """Yield (label, path or None, error or None)."""
    seen = {}
    for path in paths:
        if path.is_dir():
            files = sorted(path.rglob("*.json"))
            if not files:
                yield path.name or "directory", None, \
                    "directory holds no .json files"
            for file_path in files:
                yield _label(file_path.stem, seen), \
                    file_path, None
        elif path.is_file():
            yield _label(path.stem, seen), path, None
        else:
            yield _label(path.stem or "input", seen), None, \
                "no such input"


def _label(stem, seen):
    count = seen.get(stem, 0) + 1
    seen[stem] = count
    return stem if count == 1 else f"{stem}#{count}"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count test-not-found observations, "
                    "counts only.")
    parser.add_argument("--phrase", action="append",
                        default=None, dest="phrases")
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args(argv)
    phrases = args.phrases if args.phrases \
        else list(DEFAULT_PHRASES)
    if any(not p.strip() for p in phrases):
        print("error: phrase must not be empty",
              file=sys.stderr)
        return 2
    kind = "supplied" if args.phrases \
        else "default guesses, NOT OPENED"
    header = " ".join(
        f'{i}="{p}"'
        for i, p in enumerate(phrases, start=1))
    print(f"phrases ({kind}): {header}")

    failed = False
    read_any = False
    skipped = 0
    totals = {"observations": 0, "matching": 0,
              "malformed_content": 0}
    consistent = True
    for label, path, error in expand_inputs(args.inputs):
        if error is not None:
            print(f"error: {label}: {error}",
                  file=sys.stderr)
            failed = True
            continue
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError,
                json.JSONDecodeError):
            print(f"error: {label}: unreadable or "
                  f"invalid JSON", file=sys.stderr)
            failed = True
            continue
        if messages_of(data) is None:
            skipped += 1
            continue
        read_any = True
        result = analyze(data, phrases)
        counts = ",".join(
            f"{i}:{n}" for i, n in
            enumerate(result["phrase_counts"], start=1))
        first = result["first_step"]
        print(
            f"{label}: observations="
            f"{result['observations']} opening_messages="
            f"{result['opening_messages']} matching="
            f"{result['matching']} first_step="
            f"{first if first is not None else 'none'} "
            f"phrase_counts={counts}")
        if result["observations"] == 0:
            print(f"error: {label}: no eligible "
                  f"observations", file=sys.stderr)
            failed = True
        if result["matching"] > result["observations"] \
                or any(n > result["matching"] for n
                       in result["phrase_counts"]) \
                or (result["matching"] > 0) \
                != (first is not None):
            consistent = False
        for key in totals:
            totals[key] += result[key]
    if not read_any:
        print("error: no trajectory read", file=sys.stderr)
        failed = True
    if skipped:
        print(f"skipped_non_trajectory_json={skipped}")
    print(
        f"self_check={'ok' if consistent else 'fail'} "
        f"observations_total={totals['observations']} "
        f"matching_total={totals['matching']} "
        f"malformed_content={totals['malformed_content']} "
        f"counts_consistent="
        f"{'yes' if consistent else 'no'}")
    if not consistent:
        failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
