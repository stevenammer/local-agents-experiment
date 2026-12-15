#!/usr/bin/env python3
"""Count exact command repeats in trajectory files, sanitized. v2.

Usage:
    python3 repeat_counter.py [--self-check] run1.traj.json [...]

One line is printed per file, counts only. Command text isn't
printed, so the output can be shared without leaking what the
agent ran. The label is the file's basename, nothing else.

What changed in v2, and why:
  The real trajectory format (OPENED via doc 39, not opened
  directly here) carries the same command twice on one
  assistant message: once in the tool_calls list, where
  function.arguments is a JSON string holding "command", and
  again in the message's extra.actions list. v1 counted both
  copies, so 27 real commands showed as 54 and every command
  looked like a repeat. v2 counts one command per assistant
  message. The dedupe key is the message index, never the
  command text: identical commands on different messages
  still count once each, and the two copies on one message
  count once even if their text doesn't match exactly.

Which copy wins: tool_calls first, then extra.actions, then a
fenced bash/sh block in the content (the v1 fallback, kept for
old single-copy formats). If a message carries more than one
candidate in the winning source, only the first counts, per
the one-command-per-message rule, and --self-check reports
how many extra candidates were ignored so that loss is
visible instead of silent. If both structured copies are
present and their stripped text differs, tool_calls wins and
--self-check counts the disagreement. That priority is a
judgment call, UNTESTED against a real capture: this tool
hasn't opened one, and doc 39 doesn't say the copies can
disagree.

Definitions (unchanged from v1):
  - A repeat event is an occurrence of a command string
    beyond its first occurrence in the same trajectory.
    Comparison is exact after stripping leading and trailing
    whitespace. Internal spacing isn't normalized, and
    near-duplicates don't count.
  - repeat_rate is repeat_events / total. Since
    repeat_events is total - distinct by construction, the
    rate is also 1 - distinct / total. It's the share of
    counted commands that are re-runs of an earlier exact
    command, not the share of distinct commands that repeat.
  - A stale repeat event is a repeat event where no edit-like
    command ran between this occurrence and the previous
    occurrence of the same command, and the repeated command
    isn't itself edit-like. Re-running tests after an edit
    isn't stale.
  - A back-to-back repeat event is a repeat event whose
    previous occurrence is the immediately preceding command.

Flag, don't smooth over: the doc 39 sanitized example doesn't
fit together under these definitions. It says 27 commands,
24 distinct, one command run 6 times, 3 other pairs, repeat
rate about 11%. But 27 total and 24 distinct means
repeat_events = 27 - 24 = 3, and 3 / 27 is about 11%, while
one command 6 times plus 3 pairs means repeat_events =
(6 - 1) + 3 * (2 - 1) = 8, which needs either total 32 at
24 distinct (rate 8 / 32 = 25%) or distinct 19 at total 27
(rate 8 / 27, about 30%). No exact-count fixture satisfies
all five numbers at once. The tests pin both readings
separately and this tool reports whichever the input
actually contains; it doesn't force the 11% figure.

Edit-like detection is the v1 conservative marker list, not
proof an edit happened: sed or perl with -i, tee, patch, git
apply, git checkout/restore/reset, mv/cp/rm/mkdir/touch/
chmod, dd with of=, apply_patch, a shell redirection to a
file (not /dev/null, not a descriptor dup like 2>&1), or an
obvious in-line write call (open(...) with a w/a mode,
write_text, write_bytes). It misses edits it can't see, so
stale counts can run high, and it fires on unrelated
mutations, so they can run low. UNTESTED against real
trajectories.

Trajectory shape: a JSON object with a "messages" list (the
real shape, OPENED via doc 39), or "trajectory" / "history",
or a bare list (v1 fallbacks, NOT OPENED). Only assistant
messages count. If a real file extracts zero commands, that's
a shape mismatch to flag, not proof the run had no repeats;
--self-check makes that visible.

--self-check adds one line per file reporting total messages
versus commands counted, plus the copy bookkeeping:
assistant messages, candidate copies seen across both
structured sources, messages carrying both copies, copies
that disagreed, extra candidates ignored under the
one-per-message rule, and assistant messages with no command
found. double_count_suspected is yes only if commands
counted exceeds assistant messages, which the per-message
dedupe should make impossible; it's a guard, not a guess.

Exit codes: 0 = every file read fine, 2 = at least one file
was bad input (unreadable, invalid JSON, or no messages
list). Good files still print their line when another file
fails, and the failure goes to stderr with no command text
in it.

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


def _tool_call_commands(message):
    """Non-empty stripped commands from tool_calls, in order."""
    commands = []
    tool_calls = message.get("tool_calls")
    if not isinstance(tool_calls, list):
        return commands
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        command = call.get("command")
        if not isinstance(command, str):
            function = call.get("function")
            arguments = function.get("arguments") \
                if isinstance(function, dict) else None
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = None
            command = arguments.get("command") \
                if isinstance(arguments, dict) else None
        if isinstance(command, str) and command.strip():
            commands.append(command.strip())
    return commands


def _extra_action_commands(message):
    """Non-empty stripped commands from extra.actions, in order."""
    commands = []
    extra = message.get("extra")
    if not isinstance(extra, dict) \
            or not isinstance(extra.get("actions"), list):
        return commands
    for action in extra["actions"]:
        if not isinstance(action, dict):
            continue
        for key in ("command", "cmd"):
            if isinstance(action.get(key), str):
                if action[key].strip():
                    commands.append(action[key].strip())
                break
    return commands


def _fenced_commands(message):
    """Non-empty stripped fenced bash/sh blocks, in order."""
    commands = []
    for block in re.findall(
            r"```(?:bash|sh|shell)?\s*\n(.*?)```",
            message_text(message), re.DOTALL):
        if block.strip():
            commands.append(block.strip())
    return commands


def command_of_message(message):
    """One command for one assistant message, plus bookkeeping.

    Returns (command or None, info). The dedupe is by message:
    however many copies the message carries, at most one
    command comes out. info counts the candidate copies seen
    so --self-check can show the double copy instead of
    hiding it.
    """
    tool_calls = _tool_call_commands(message)
    extra_actions = _extra_action_commands(message)
    info = {
        "candidate_copies": len(tool_calls) + len(extra_actions),
        "both_copies": bool(tool_calls and extra_actions),
        "copies_disagree": bool(
            tool_calls and extra_actions
            and tool_calls[0] != extra_actions[0]),
        "extra_candidates_ignored": 0,
    }
    if tool_calls:
        info["extra_candidates_ignored"] = len(tool_calls) - 1
        return tool_calls[0], info
    if extra_actions:
        info["extra_candidates_ignored"] = len(extra_actions) - 1
        return extra_actions[0], info
    fenced = _fenced_commands(message)
    if fenced:
        info["candidate_copies"] = len(fenced)
        info["extra_candidates_ignored"] = len(fenced) - 1
        return fenced[0], info
    return None, info


def analyze(data):
    """Command sequence plus message bookkeeping for one file."""
    messages = messages_of(data)
    sequence = []
    stats = {
        "messages": len(messages),
        "assistant_messages": 0,
        "candidate_copies": 0,
        "both_copies_messages": 0,
        "copies_disagree_messages": 0,
        "extra_candidates_ignored": 0,
        "assistant_without_command": 0,
    }
    for message in messages:
        if not isinstance(message, dict) \
                or message.get("role") != "assistant":
            continue
        stats["assistant_messages"] += 1
        command, info = command_of_message(message)
        stats["candidate_copies"] += info["candidate_copies"]
        stats["both_copies_messages"] += info["both_copies"]
        stats["copies_disagree_messages"] += \
            info["copies_disagree"]
        stats["extra_candidates_ignored"] += \
            info["extra_candidates_ignored"]
        if command is None:
            stats["assistant_without_command"] += 1
        else:
            sequence.append(command)
    stats["commands_counted"] = len(sequence)
    stats["double_count_suspected"] = (
        stats["commands_counted"] > stats["assistant_messages"])
    return sequence, stats


def command_sequence(data):
    """One command per assistant message, in order."""
    return analyze(data)[0]


def count_repeats(data):
    """Per-run repeat counts for one trajectory. Counts only."""
    sequence, stats = analyze(data)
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

    result = {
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
    result.update(stats)
    return result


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


def format_self_check(label, counts):
    suspected = "yes" if counts["double_count_suspected"] \
        else "no"
    return (
        f"{label} self-check: messages={counts['messages']} "
        f"assistant_messages={counts['assistant_messages']} "
        f"commands_counted={counts['commands_counted']} "
        f"candidate_copies={counts['candidate_copies']} "
        f"both_copies_messages="
        f"{counts['both_copies_messages']} "
        f"copies_disagree_messages="
        f"{counts['copies_disagree_messages']} "
        f"extra_candidates_ignored="
        f"{counts['extra_candidates_ignored']} "
        f"assistant_without_command="
        f"{counts['assistant_without_command']} "
        f"double_count_suspected={suspected}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count exact command repeats per trajectory "
                    "file, sanitized (counts only).")
    parser.add_argument("--self-check", action="store_true",
                        help="also report total messages versus "
                             "commands counted, per file")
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
        if args.self_check:
            print(format_self_check(label, counts))
    return status


if __name__ == "__main__":
    sys.exit(main())
