#!/usr/bin/env python3
"""Report observation sizes per task across runs, lengths only.

Usage:
    python3 obs_size_trend.py [--self-check] [--histogram] run_dir [...]
    python3 obs_size_trend.py [--self-check] [--histogram] run.traj.json [...]

Version 2 (queue 18, doc 42) changes two things and nothing
else. First, a JSON file that isn't a trajectory (valid JSON
with no messages list anywhere, for example a
canary-receipt.json sitting in the run directory) is skipped
quietly instead of printing a per-file error: no line for the
file, and one summary line at the very end,
skipped_non_trajectory_json=N, printed only when N is above
zero. Skipping alone doesn't fail the run. Invalid JSON,
unreadable files, and trajectory-shaped files with zero
observations still fail closed exactly as v1 did, because a
corrupt or empty trajectory shouldn't pass silently just
because receipts now do. One guard stays: if every input was
skipped and no trajectory was read at all, that's an error
and exit code 2, since pointing the tool at the wrong
directory shouldn't look like a clean empty result. The same
skip rule applies to a file passed directly on the command
line, not only to files found inside a directory; the summary
count is how you can tell it happened. Second, --histogram
adds one line per task right after its main line (before any
self-check line) with observation length counts in five
buckets: 0-500, 500-2000, 2000-5000, 5000-10000, 10000+.
Buckets are lower bound inclusive, upper bound exclusive, so
an observation of exactly 500 chars lands in 500-2000, not
0-500, and exactly 10000 lands in 10000+. The labels are the
ones doc 42 asked for; the boundary rule is stated here
because the labels alone don't settle it. Bucket counts sum
to the observation count on the main line, and
counts_consistent checks that sum whether or not
--histogram is passed. Lengths only, as everywhere here.

Files and directories can be mixed, and each argument is
one run, in argument order. A directory is searched
recursively for files ending in .json, in sorted path
order, and every file from one directory argument shares
that argument's run number (run=1 for the first argument,
run=2 for the second, and so on). One line is printed per
trajectory file. The label is the file name stem only,
never a directory path, exactly as overflow_by_step does
it, and no message content, task text, or task id is ever
printed. If two files in one invocation share a stem,
later ones get a #2, #3, ... suffix so the lines stay
tellable apart without printing paths.

Trend view: after the per-file lines, one trend line is
printed for each stem that turned up more than once. The
same stem in different run arguments is read as the same
task in different runs, so pass the run directories in
run order (oldest first) and don't pass two files with
the same stem from inside one run, because the tool can't
tell those apart from the same task in two runs without
printing paths, and it won't print paths. Trend values
are in input order and cover only the files that were
read fine. mean_delta_first_to_last is last mean minus
first mean, plain arithmetic, not a claim about why it
moved. It's "none" if either end has no observations.

Real format (doc 41, and doc 40 via overflow_by_step;
OPENED there, NOT OPENED here): the top level is a JSON
object with a "messages" list, assistant messages carry
"extra.actions", and "info.exit_status" holds the exit
string. A non-assistant message is an observation.
Overflow means that exit string contains
ContextWindowExceededError, matched case-insensitively
ignoring every non-alphanumeric character, as in
overflow_by_step. The exit string itself is never
printed, only overflow=yes or overflow=no. It's printed
here because a run that overflowed is cut short, and
that matters when you're comparing mean sizes.

Step numbering, matched to overflow_by_step:
  - A step is one assistant message, counted in list
    order starting at 1. A message counts as assistant
    if its role is "assistant" (case-insensitive), or if
    its role is missing or unknown and it carries an
    "extra.actions" list. An explicit non-assistant role
    wins over a stray extra.actions list.
  - biggest_obs_step is the number of assistant steps
    recorded before the biggest observation. So an
    observation that came back after step 3 has step 3,
    and an opening system or user message, before any
    assistant step, has step 0. If the biggest
    observation sits after the last assistant message,
    its step is the total assistant step count, which
    matches overflow_by_step's overflow_step convention
    for the trailing observation that filled the window.
  - Ties: the earliest observation wins, so
    biggest_obs_step is the first step at which the
    maximum length fell. biggest_ties says how many
    observations shared that maximum, so a tie isn't
    hidden.

Mean and max:
  - mean_obs_chars is total observation characters
    divided by the number of observations, printed to
    one decimal place (Python's format rounding). The
    exact total and count are on the same line, so
    nobody has to trust the rounded mean.
  - max_obs_chars is the single largest observation
    length, which is overflow_by_step's
    largest_observation_chars first entry for the same
    file, because the observation set and the length
    definition below are copied from that tool on
    purpose. Numbers from the two tools should agree
    file for file; if they don't, that's a bug in one
    of them, not a difference in definition.

Observations and lengths, copied from overflow_by_step:
  An observation is any non-assistant message before
  the cutoff, whatever its role: system, user, tool, or
  other. That includes the opening prompt. Only the
  character length of the content is counted, never the
  content itself. Characters are Python string length
  (Unicode code points), not bytes and not tokens.
  Content shapes handled: a string counts its length; a
  list counts the sum of its parts, where a part is a
  string or a dict whose "text" or "content" value is a
  string or a nested list of parts; a dict content is
  treated as one such part; missing or null content
  counts 0. Anything else (a number, a dict with no text
  or content string, an odd list part) counts 0 and is
  tallied as malformed content in --self-check instead
  of being guessed at. Assistant message content is
  never counted, and command text inside extra.actions
  isn't counted either.

The cutoff, also copied from overflow_by_step: by
default it's the end of the messages list. One
defensive exception: if the run overflowed and a
message is itself an overflow marker (a non-assistant
message whose exit_status or error field, top level or
inside "extra", names the overflow error, or whose role
is error, exit, or system_error and whose content names
it), the cutoff is that message and everything from it
onward is excluded. A plain observation that merely
mentions the error name in tool output is not a marker.
Whether any real harness appends a marker message is
NOT OPENED. --self-check reports messages_after_cutoff
and the excluded observation characters so an exclusion
is visible, never silent.

Defensive fallbacks, all labeled NOT OPENED and mirrored
from overflow_by_step: a top-level list is read as the
messages list with no exit string, a top-level
"exit_status" is read if "info.exit_status" is absent,
and "trajectory" or "history" lists are read if
"messages" is absent. A non-string exit_status, a
non-dict "info", and non-dict entries in the messages
list are counted in --self-check and otherwise ignored,
not treated as fatal.

What's fatal per file: unreadable file or invalid JSON.
Valid JSON with no messages list anywhere (including a top
level that isn't an object or list) is not fatal in v2; it's
skipped and counted in the one summary line described above.
Good files still print when another file fails. Zero observations is handled fail-closed: the
line still prints with mean, max, and biggest step as
"none" (never a made-up 0), an error goes to stderr,
and the exit code is 2, because a real trajectory with
no system, user, or tool message at all is a shape
mismatch to flag, not a run with tiny observations. The
same goes for a missing file or directory argument and
a directory with no .json files in it.

--self-check adds one line per file, in the
overflow_by_step style: total messages versus messages
before the cutoff, assistant messages and how they were
identified, the role breakdown, observations counted
and excluded, content shapes seen, malformed tallies,
whether an exit string and an overflow marker were
found, the cutoff reason, and counts_consistent, which
is yes only if assistant plus non-assistant plus
malformed messages equals messages before the cutoff,
the mean times the observation count lands back on the
character total (within the one-decimal rounding), the
max doesn't pass the total, and the biggest step sits
between 0 and the assistant step count.

Exit codes: 0 = every trajectory read fine and had at
least one observation (skipped non-trajectory JSON doesn't
count against this), 2 = at least one file or directory was
bad input, a trajectory had zero observations, or no
trajectory was read at all. Failures go to stderr with the
stem label and a plain reason, no paths and no content.

Real runs: v1 ran on real v5, v9, and v10 trajectories
(OPENED, doc 42), which is where the skip request came
from. The v2 changes themselves are UNTESTED against a real
capture; every fixture in the tests is synthetic, and the
receipt shape in the tests is invented, not copied from a
real canary-receipt.json, whose contents are NOT OPENED
here. The format facts above come from doc 41 and the
overflow_by_step header, which came from doc 40.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

OVERFLOW_NEEDLE = "contextwindowexceedederror"
MARKER_ROLES = {"error", "exit", "system_error"}
KNOWN_ROLES = ("system", "user", "tool")
# (label, lower inclusive, upper exclusive or None).
HISTOGRAM_BUCKETS = (
    ("0-500", 0, 500),
    ("500-2000", 500, 2000),
    ("2000-5000", 2000, 5000),
    ("5000-10000", 5000, 10000),
    ("10000+", 10000, None),
)


def _normalized(text):
    """Lowercase alphanumeric only, for the overflow match."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def contains_overflow(text):
    """True if a string names the overflow error, any spelling."""
    return isinstance(text, str) \
        and OVERFLOW_NEEDLE in _normalized(text)


def messages_of(data):
    """The messages list, or ValueError with a safe message."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a messages list: expected a JSON object "
        "with a messages list, or a top-level list of messages")


def exit_status_of(data):
    """(exit string or None, found, is_string) for one file.

    info.exit_status is the real location. A top-level
    exit_status is a defensive fallback, NOT OPENED, read
    only when the real one is absent.
    """
    raw = None
    found = False
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict) and "exit_status" in info:
            raw = info["exit_status"]
            found = True
        elif "exit_status" in data:
            raw = data["exit_status"]
            found = True
    if not found:
        return None, False, False
    if isinstance(raw, str):
        return raw, True, True
    return None, True, False


def role_of(message):
    role = message.get("role")
    if isinstance(role, str) and role.strip():
        return role.strip().lower()
    return None


def has_extra_actions(message):
    extra = message.get("extra")
    return isinstance(extra, dict) \
        and isinstance(extra.get("actions"), list)


NON_ASSISTANT_ROLES = {
    "system", "user", "tool", "function", "environment",
    "error", "exit", "system_error",
}


def is_assistant(message):
    """(is_assistant, by_role, by_extra_only) for one message.

    An explicit non-assistant role wins over extra.actions.
    The extra.actions fallback fires only when the role is
    missing or unknown.
    """
    role = role_of(message)
    by_role = role == "assistant"
    by_extra = has_extra_actions(message) \
        and role not in NON_ASSISTANT_ROLES
    return by_role or by_extra, by_role, by_extra and not by_role


def content_length(content):
    """(characters, shape, malformed) for one content value.

    Copied from overflow_by_step so lengths agree across
    tools. Counts characters only. Shape is one of string,
    list, dict, missing, or other, for the self-check
    tally. Malformed counts the pieces that couldn't be
    read as text and so contributed 0.
    """
    if content is None:
        return 0, "missing", 0
    if isinstance(content, str):
        return len(content), "string", 0
    if isinstance(content, list):
        total = 0
        malformed = 0
        for part in content:
            length, _shape, bad = _part_length(part)
            total += length
            malformed += bad
        return total, "list", malformed
    if isinstance(content, dict):
        length, _shape, bad = _part_length(content)
        return length, "dict", bad
    return 0, "other", 1


def _part_length(part):
    if isinstance(part, str):
        return len(part), "string", 0
    if isinstance(part, list):
        total = 0
        malformed = 0
        for sub in part:
            length, _shape, bad = _part_length(sub)
            total += length
            malformed += bad
        return total, "list", malformed
    if isinstance(part, dict):
        for key in ("text", "content"):
            if key in part:
                value = part[key]
                if isinstance(value, (str, list, dict)):
                    return content_length(value)
                if value is None:
                    return 0, "missing", 0
                return 0, "other", 1
        return 0, "dict", 1
    if part is None:
        return 0, "missing", 0
    return 0, "other", 1


def is_overflow_marker(message):
    """True for a message that itself records the overflow.

    Narrow on purpose, same rule as overflow_by_step: an
    exit_status or error field naming the error, or an
    error-style role whose content names it. Tool output
    mentioning the name doesn't qualify.
    """
    assistant, _by_role, _by_extra = is_assistant(message)
    if assistant:
        return False
    fields = [message.get("exit_status"), message.get("error")]
    extra = message.get("extra")
    if isinstance(extra, dict):
        fields.append(extra.get("exit_status"))
        fields.append(extra.get("error"))
    if any(contains_overflow(field) for field in fields):
        return True
    if role_of(message) in MARKER_ROLES:
        length_text = _content_text(message.get("content"))
        return contains_overflow(length_text)
    return False


def _content_text(content):
    """Content as text for marker matching only, never printed."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_content_text(part) for part in content)
    if isinstance(content, dict):
        for key in ("text", "content"):
            if key in content:
                return _content_text(content[key])
    return ""


def analyze(data):
    """Observation size summary plus bookkeeping for one file."""
    messages = messages_of(data)
    exit_status, exit_found, exit_is_string = exit_status_of(data)
    overflow = contains_overflow(exit_status)

    cutoff = len(messages)
    cutoff_reason = "end_of_messages"
    marker_found = False
    if overflow:
        for index, message in enumerate(messages):
            if isinstance(message, dict) \
                    and is_overflow_marker(message):
                cutoff = index
                cutoff_reason = "overflow_marker"
                marker_found = True
                break

    stats = {
        "messages": len(messages),
        "messages_before_cutoff": cutoff,
        "messages_after_cutoff": len(messages) - cutoff,
        "assistant_messages": 0,
        "assistant_messages_total": 0,
        "assistant_by_role": 0,
        "assistant_by_extra_only": 0,
        "non_assistant_messages": 0,
        "malformed_messages": 0,
        "observations": 0,
        "observations_after_cutoff": 0,
        "observation_chars_after_cutoff": 0,
        "content_string": 0,
        "content_list": 0,
        "content_dict": 0,
        "content_missing": 0,
        "content_other": 0,
        "malformed_content": 0,
        "exit_status_found": exit_found,
        "exit_status_is_string": exit_is_string,
        "overflow_marker_found": marker_found,
        "cutoff_reason": cutoff_reason,
    }
    for role in KNOWN_ROLES:
        stats[f"role_{role}"] = 0
    stats["role_other"] = 0
    stats["role_missing"] = 0

    # (length, assistant steps before it) per observation,
    # in list order. Earliest wins a tie for biggest, so a
    # later length has to be strictly greater to take over.
    records = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            if index < cutoff:
                stats["malformed_messages"] += 1
            continue
        assistant, by_role, by_extra_only = is_assistant(message)
        if assistant:
            stats["assistant_messages_total"] += 1
        if index >= cutoff:
            if not assistant:
                length, _shape, _bad = content_length(
                    message.get("content"))
                stats["observations_after_cutoff"] += 1
                stats["observation_chars_after_cutoff"] += length
            continue
        if assistant:
            stats["assistant_messages"] += 1
            stats["assistant_by_role"] += by_role
            stats["assistant_by_extra_only"] += by_extra_only
            continue
        stats["non_assistant_messages"] += 1
        role = role_of(message)
        if role in KNOWN_ROLES:
            stats[f"role_{role}"] += 1
        elif role is None:
            stats["role_missing"] += 1
        else:
            stats["role_other"] += 1
        length, shape, bad = content_length(message.get("content"))
        stats[f"content_{shape}"] += 1
        stats["malformed_content"] += bad
        stats["observations"] += 1
        records.append((length, stats["assistant_messages"]))

    observation_chars = sum(length for length, _step in records)
    if records:
        max_chars = max(length for length, _step in records)
        biggest_step = next(
            step for length, step in records
            if length == max_chars)
        biggest_ties = sum(
            1 for length, _step in records
            if length == max_chars)
        mean_chars = observation_chars / len(records)
    else:
        max_chars = None
        biggest_step = None
        biggest_ties = 0
        mean_chars = None

    histogram = tuple(
        sum(1 for length, _step in records
            if length >= low
            and (high is None or length < high))
        for _label, low, high in HISTOGRAM_BUCKETS)
    result = {
        "histogram": histogram,
        "overflow": overflow,
        "assistant_steps": stats["assistant_messages"],
        "observation_chars": observation_chars,
        "mean_obs_chars": mean_chars,
        "max_obs_chars": max_chars,
        "biggest_obs_step": biggest_step,
        "biggest_ties": biggest_ties,
    }
    stats["counts_consistent"] = (
        stats["assistant_messages"]
        + stats["non_assistant_messages"]
        + stats["malformed_messages"]
        == stats["messages_before_cutoff"]
        and stats["observations"] == len(records)
        and sum(histogram) == len(records)
        and (not records or (
            max_chars <= observation_chars
            and abs(mean_chars * len(records)
                    - observation_chars) < 0.001
            and 0 <= biggest_step
            <= stats["assistant_messages"]
            and biggest_ties >= 1)))
    result.update(stats)
    return result


def _yes_no(flag):
    return "yes" if flag else "no"


def _mean_text(mean):
    return "none" if mean is None else f"{mean:.1f}"


def _none_or(value):
    return "none" if value is None else str(value)


def format_line(label, run, result):
    return (
        f"{label}: run={run} "
        f"overflow={_yes_no(result['overflow'])} "
        f"assistant_steps={result['assistant_steps']} "
        f"observations={result['observations']} "
        f"observation_chars={result['observation_chars']} "
        f"mean_obs_chars={_mean_text(result['mean_obs_chars'])} "
        f"max_obs_chars={_none_or(result['max_obs_chars'])} "
        f"biggest_obs_step="
        f"{_none_or(result['biggest_obs_step'])} "
        f"biggest_ties={result['biggest_ties']}")


def format_histogram(label, result):
    """One bucket-count line for one task, lengths only."""
    counts = " ".join(
        f"{bucket}={count}"
        for (bucket, _low, _high), count
        in zip(HISTOGRAM_BUCKETS, result["histogram"]))
    return f"{label} histogram: {counts}"


def format_trend(stem, results):
    """One trend line for a stem seen in more than one run."""
    means = ",".join(
        _mean_text(result["mean_obs_chars"])
        for result in results)
    maxes = ",".join(
        _none_or(result["max_obs_chars"]) for result in results)
    steps = ",".join(
        _none_or(result["biggest_obs_step"])
        for result in results)
    first = results[0]["mean_obs_chars"]
    last = results[-1]["mean_obs_chars"]
    if first is None or last is None:
        delta_text = "none"
    else:
        delta = last - first
        if round(delta, 1) == 0:
            delta = 0.0
        delta_text = f"{delta:+.1f}"
    return (
        f"{stem} trend: runs={len(results)} "
        f"mean_obs_chars={means} "
        f"max_obs_chars={maxes} "
        f"biggest_obs_step={steps} "
        f"mean_delta_first_to_last={delta_text}")


def format_self_check(label, result):
    return (
        f"{label} self-check: "
        f"messages={result['messages']} "
        f"messages_before_cutoff="
        f"{result['messages_before_cutoff']} "
        f"messages_after_cutoff="
        f"{result['messages_after_cutoff']} "
        f"assistant_messages={result['assistant_messages']} "
        f"assistant_messages_total="
        f"{result['assistant_messages_total']} "
        f"assistant_by_role={result['assistant_by_role']} "
        f"assistant_by_extra_only="
        f"{result['assistant_by_extra_only']} "
        f"non_assistant_messages="
        f"{result['non_assistant_messages']} "
        f"role_system={result['role_system']} "
        f"role_user={result['role_user']} "
        f"role_tool={result['role_tool']} "
        f"role_other={result['role_other']} "
        f"role_missing={result['role_missing']} "
        f"observations={result['observations']} "
        f"observations_after_cutoff="
        f"{result['observations_after_cutoff']} "
        f"observation_chars_after_cutoff="
        f"{result['observation_chars_after_cutoff']} "
        f"content_string={result['content_string']} "
        f"content_list={result['content_list']} "
        f"content_dict={result['content_dict']} "
        f"content_missing={result['content_missing']} "
        f"content_other={result['content_other']} "
        f"malformed_messages={result['malformed_messages']} "
        f"malformed_content={result['malformed_content']} "
        f"exit_status_found="
        f"{_yes_no(result['exit_status_found'])} "
        f"exit_status_is_string="
        f"{_yes_no(result['exit_status_is_string'])} "
        f"overflow_marker_found="
        f"{_yes_no(result['overflow_marker_found'])} "
        f"cutoff_reason={result['cutoff_reason']} "
        f"counts_consistent="
        f"{_yes_no(result['counts_consistent'])}")


def expand_inputs(names):
    """Yield (label, stem, run, path or None, error or None).

    Each argument is one run, numbered from 1 in argument
    order. Directories expand to their .json files,
    recursively, sorted. Labels are file name stems,
    deduplicated with a numeric suffix, as overflow_by_step
    does it. The stem is the label without the suffix, for
    trend grouping. Errors carry a plain reason only.
    """
    seen = {}
    for run, name in enumerate(names, start=1):
        path = Path(name)
        if path.is_dir():
            files = sorted(
                p for p in path.rglob("*.json") if p.is_file())
            if not files:
                label, stem = _label(
                    path.name or "directory", seen)
                yield label, stem, run, None, \
                    "no .json files in directory"
                continue
            for file_path in files:
                label, stem = _label(file_path.stem, seen)
                yield label, stem, run, file_path, None
        elif path.is_file():
            label, stem = _label(path.stem, seen)
            yield label, stem, run, path, None
        else:
            label, stem = _label(path.stem or "input", seen)
            yield label, stem, run, None, \
                "not a file or directory"


def _label(stem, seen):
    stem = stem.replace("\n", " ").replace("\r", " ").strip() \
        or "input"
    count = seen.get(stem, 0) + 1
    seen[stem] = count
    label = stem if count == 1 else f"{stem}#{count}"
    return label, stem


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report mean and max observation length "
                    "per task across runs, and the step the "
                    "biggest observation fell at, sanitized "
                    "(lengths only).")
    parser.add_argument("--self-check", action="store_true",
                        help="also report total messages versus "
                             "messages before the cutoff, per file")
    parser.add_argument("--histogram", action="store_true",
                        help="also report observation length "
                             "counts per bucket, per file")
    parser.add_argument("trajectories", nargs="+",
                        help="run director(ies) or trajectory "
                             "JSON file(s), oldest run first")
    args = parser.parse_args(argv)
    status = 0
    skipped = 0
    trajectories_read = 0
    by_stem = {}
    stem_order = []
    for label, stem, run, path, error in \
            expand_inputs(args.trajectories):
        if error is not None:
            print(f"error: {label}: {error}", file=sys.stderr)
            status = 2
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            print(f"error: {label}: unreadable file",
                  file=sys.stderr)
            status = 2
            continue
        except UnicodeDecodeError:
            print(f"error: {label}: not valid UTF-8 text",
                  file=sys.stderr)
            status = 2
            continue
        try:
            data = json.loads(text)
        except ValueError:
            print(f"error: {label}: invalid JSON",
                  file=sys.stderr)
            status = 2
            continue
        try:
            result = analyze(data)
        except ValueError:
            # Valid JSON, no messages list: not a trajectory,
            # for example a receipt file in the run dir.
            # Skip it quietly and count it once at the end.
            skipped += 1
            continue
        trajectories_read += 1
        print(format_line(label, run, result))
        if args.histogram:
            print(format_histogram(label, result))
        if args.self_check:
            print(format_self_check(label, result))
        if result["observations"] == 0:
            print(f"error: {label}: no observations found",
                  file=sys.stderr)
            status = 2
        if stem not in by_stem:
            by_stem[stem] = []
            stem_order.append(stem)
        by_stem[stem].append(result)
    for stem in stem_order:
        results = by_stem[stem]
        if len(results) > 1:
            print(format_trend(stem, results))
    if skipped:
        print(f"skipped_non_trajectory_json={skipped}")
        if trajectories_read == 0:
            print("error: no trajectory files read, "
                  "every JSON input was skipped",
                  file=sys.stderr)
            status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())
