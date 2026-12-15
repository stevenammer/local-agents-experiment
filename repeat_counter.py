#!/usr/bin/env python3
"""Count exact command repeats in trajectory files, sanitized.

Usage:
    python3 repeat_counter.py run1.traj.json [run2.traj.json ...]

One line is printed per file, counts only. Command text is never
printed, so the output can be shared without leaking what the
agent ran. The label is the file's basename, nothing else.

Definitions:
  - A repeat event is an occurrence of a command string beyond
    its first occurrence in the same trajectory. Comparison is
    exact after stripping leading and trailing whitespace.
    Internal spacing isn't normalized, and near-duplicates (same
    command, different flag) don't count. That's the same
    definition repeat_command_detector.py uses, on purpose, so
    the two tools can't quietly disagree about what a repeat is.
  - A stale repeat event is a repeat event where no edit-like
    command ran between this occurrence and the previous
    occurrence of the same command, and the repeated command
    isn't itself edit-like. That's the shape F14 targets: same
    exact command, nothing relevant changed since. Re-running
    tests after an edit isn't stale, and that's the repeat F14
    must not block.
  - A back-to-back repeat event is a repeat event whose previous
    occurrence is the immediately preceding command. It's a
    subset of stale repeats unless the command is edit-like.

Edit-like detection is a conservative marker list, not proof an
edit happened. A command counts as edit-like only if it carries
a clear mutation marker: sed or perl with -i, tee, patch, git
apply, git checkout/restore/reset, mv/cp/rm/mkdir/touch/chmod,
dd with of=, apply_patch, a shell redirection to a file (not
/dev/null, not a descriptor dup like 2>&1), or an obvious
in-line write call (open(...) with a w/a mode, write_text,
write_bytes). It misses real edits it can't see, for example
running a separate edit script, so stale counts can run high.
It also fires on mutations that don't matter to the repeated
command, for example copying an unrelated file, so stale counts
can run low. Treat the stale count as a screening signal with
error in both directions, not as ground truth. UNTESTED
against real trajectories.

Where this differs from repeat_command_detector.py (OPENED):
that tool lists commands run 3 or more times and prints them
truncated, exiting 1 when it finds one. This tool counts every
repeat event, prints no command text at all, takes many files
at once, adds the stale and back-to-back splits, and exits 0
whenever the input reads fine, repeats or not, because it's a
counter, not an alarm.

Trajectory shape follows the detector: a JSON object with a
"messages" list (or "trajectory" / "history"), or a bare list.
Assistant commands come from extra.actions[].command (or cmd),
from tool_calls (a direct "command", or function.arguments as a
JSON string or object holding "command"), or, when a message
has no structured action, from a fenced bash/sh block in its
content. Every variant is UNTESTED against a real capture and
real trajectories are NOT OPENED here. If a real file extracts
zero commands, that's a shape mismatch to flag, not proof the
run had no repeats.

Exit codes: 0 = every file read fine, 2 = at least one file was
bad input (unreadable, invalid JSON, or no messages list).
Good files still print their line when another file fails, and
the failure goes to stderr with no command text in it.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

EDIT_PATTERNS = [
    r"\bsed\b[^|;]*\s-i\b",
    r"\bperl\b[^|;]*\s-i\b",
    r"\btee\b",
    r"\bpatch\b",
    r"\bgit\s+apply\b",
    r"\bgit\s+(?:checkout|restore|reset)\b",
    r"\b(?:mv|cp|rm|mkdir|touch|chmod)\b",
    r"\bdd\b[^|;]*\bof=",
    r"\bapply_patch\b",
    r"\bopen\s*\([^)]*['\"][wa]",
    r"\bwrite_(?:text|bytes)\b",
    # Redirection to a file: > or >>, optionally fd-prefixed,
    # but not /dev/null and not a descriptor dup like 2>&1.
    r"(?:^|[\s;|&])(?:[0-9])?>>?\s*(?!/dev/null\b|&)[^\s;|&]+",
]
EDIT_RE = re.compile("|".join(f"(?:{p})" for p in EDIT_PATTERNS))


def is_edit_like(command):
    return bool(EDIT_RE.search(command))


def messages_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a messages list: expected a JSON object "
        "with a messages (or trajectory, or history) list, or "
        "a top-level list of messages")


def message_text(message):
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                for key in ("text", "content"):
                    if isinstance(part.get(key), str):
                        parts.append(part[key])
                        break
        return "".join(parts)
    return "" if content is None else json.dumps(content)


def commands_of(message):
    """Command strings on one assistant message, [] if none."""
    commands = []
    extra = message.get("extra")
    if isinstance(extra, dict) and isinstance(extra.get("actions"), list):
        for action in extra["actions"]:
            if isinstance(action, dict):
                for key in ("command", "cmd"):
                    if isinstance(action.get(key), str):
                        commands.append(action[key])
                        break
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list):
        for call in tool_calls:
            if not isinstance(call, dict):
                continue
            if isinstance(call.get("command"), str):
                commands.append(call["command"])
                continue
            function = call.get("function")
            arguments = function.get("arguments") \
                if isinstance(function, dict) else None
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = None
            if isinstance(arguments, dict) \
                    and isinstance(arguments.get("command"), str):
                commands.append(arguments["command"])
    if not commands:
        for block in re.findall(
                r"```(?:bash|sh|shell)?\s*\n(.*?)```",
                message_text(message), re.DOTALL):
            if block.strip():
                commands.append(block.strip())
    return commands


def command_sequence(data):
    """Every assistant command in order, stripped, non-empty."""
    sequence = []
    for message in messages_of(data):
        if not isinstance(message, dict) \
                or message.get("role") != "assistant":
            continue
        for command in commands_of(message):
            key = command.strip()
            if key:
                sequence.append(key)
    return sequence


def count_repeats(data):
    """Per-run repeat counts for one trajectory. Counts only."""
    sequence = command_sequence(data)
    counts = Counter(sequence)
    total = len(sequence)
    repeat_events = sum(n - 1 for n in counts.values())
    distinct_repeated = sum(1 for n in counts.values() if n >= 2)
    max_count = max(counts.values(), default=0)

    stale = 0
    back_to_back = 0
    last_index = {}
    edit_prefix = [0]
    for command in sequence:
        edit_prefix.append(
            edit_prefix[-1] + (1 if is_edit_like(command) else 0))
    for index, command in enumerate(sequence):
        previous = last_index.get(command)
        if previous is not None:
            if index == previous + 1:
                back_to_back += 1
            edits_between = (
                edit_prefix[index] - edit_prefix[previous + 1])
            if edits_between == 0 and not is_edit_like(command):
                stale += 1
        last_index[command] = index

    return {
        "total": total,
        "distinct": len(counts),
        "repeat_events": repeat_events,
        "distinct_repeated": distinct_repeated,
        "max_count": max_count,
        "repeat_rate": repeat_events / total if total else 0.0,
        "stale_repeat_events": stale,
        "stale_rate": stale / total if total else 0.0,
        "back_to_back": back_to_back,
    }


def format_line(label, counts):
    return (
        f"{label}: total={counts['total']} "
        f"distinct={counts['distinct']} "
        f"repeat_events={counts['repeat_events']} "
        f"distinct_repeated={counts['distinct_repeated']} "
        f"max_count={counts['max_count']} "
        f"repeat_rate={counts['repeat_rate']:.3f} "
        f"stale_repeat_events={counts['stale_repeat_events']} "
        f"stale_rate={counts['stale_rate']:.3f} "
        f"back_to_back={counts['back_to_back']}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count exact command repeats per trajectory "
                    "file, sanitized (counts only).")
    parser.add_argument("trajectories", nargs="+",
                        help="trajectory JSON file(s)")
    args = parser.parse_args(argv)
    status = 0
    for name in args.trajectories:
        label = Path(name).name.replace("\n", " ")
        try:
            data = json.loads(
                Path(name).read_text(encoding="utf-8"))
            counts = count_repeats(data)
        except (OSError, ValueError) as error:
            print(f"error: {label}: {error}", file=sys.stderr)
            status = 2
            continue
        print(format_line(label, counts))
    return status


if __name__ == "__main__":
    sys.exit(main())
