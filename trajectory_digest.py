#!/usr/bin/env python3
"""Print an exactly-10-line digest of each trajectory file.

Usage:
    python3 trajectory_digest.py run1.traj.json
    python3 trajectory_digest.py run1.traj.json run2.traj.json

Each trajectory gets exactly 10 lines, no separator lines,
so digests can be diffed and counted mechanically:

    trajectory: <base name only>
    steps: <assistant steps>
    commands: <commands found>
    first-edit step: <step number, or "none detected">
    repeat commands: <D> distinct repeated, <E> extra runs
    most repeated: <command, truncated> x<N>  (or "none")
    longest observation: <C> chars at message <I>
    exit status: <status, or "unknown">
    patch bytes: <N, or "unknown">
    commands truncated for display: <K>

No task text is printed: the first user message, system
prompt, and observation bodies never appear. The only
command ever shown is the most repeated one, capped at 80
chars; anything longer is cut to 77 chars plus "..." and
counted on the last line, so a truncated command can't be
mistaken for the whole thing. A command that's exactly 80
chars isn't truncated.

Assumed trajectory shape (stated because real trajectories
are NOT OPENED here; this follows the shape earlier tools
in this series already assume): a JSON object with a
"messages" list (or "trajectory" / "history", or a bare
list), an optional "info" object, assistant commands under
extra.actions[].command, and observations as user/tool role
messages. Variants also handled, each UNTESTED against a
real capture: tool_calls entries (a direct "command", or
function.arguments as a JSON string or object holding
"command"), a fenced bash/sh block in assistant content
when there's no structured action, content as a list of
parts, exit status under info.exit_status or
extra.exit_status, and patch text under info.patch,
info.model_patch, or extra.patch. If a real capture uses
different keys, fields read "unknown" or 0 rather than
invented values; that's the failure mode to check first.

First-edit detection is a heuristic over command text only:
sed -i, tee to a file, a > or >> redirect to something
that isn't /dev/null or an fd, patch, git apply, and
common in-place editors (perl -i, python -c writing is
NOT detected). It can't see edits made any other way, so
"none detected" means the heuristic saw nothing, not that
nothing changed. UNTESTED against real command logs.

Patch bytes counts UTF-8 bytes of the patch string when
one is present, including 0 for an empty patch, which is
a real outcome and reads differently from "unknown" (no
patch field found at all).

Exit codes: 0 = every file digested
Exit codes: 2 = bad input (unreadable file, not JSON, no messages list)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

MAX_COMMAND_CHARS = 80
OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
EDIT_PATTERNS = (
    r"\bsed\s+(-\S*\s+)*-i\b",
    r"\bperl\s+(-\S*\s+)*-i\b",
    r"\btee\s+(?!/dev/null\b)\S",
    r"(?<![\d&>])>>?\s*(?!/dev/null\b|&)[^\s|;&]+",
    r"\bpatch\s+(-\S+\s+)*<",
    r"\bgit\s+apply\b",
)
EDIT_RE = re.compile("|".join(f"(?:{p})" for p in EDIT_PATTERNS))
FENCED_RE = re.compile(r"```(?:bash|sh)\n(.*?)```", re.DOTALL)


def _content_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) \
                    and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "".join(parts)
    return ""


def _commands_of(message):
    """Command strings on one assistant message, maybe empty."""
    commands = []
    extra = message.get("extra")
    if isinstance(extra, dict):
        actions = extra.get("actions")
        if isinstance(actions, list):
            for action in actions:
                if isinstance(action, dict) \
                        and isinstance(action.get("command"), str):
                    commands.append(action["command"])
    if commands:
        return commands
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list):
        for call in tool_calls:
            if not isinstance(call, dict):
                continue
            if isinstance(call.get("command"), str):
                commands.append(call["command"])
                continue
            function = call.get("function")
            if isinstance(function, dict):
                arguments = function.get("arguments")
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except ValueError:
                        arguments = None
                if isinstance(arguments, dict) \
                        and isinstance(arguments.get("command"), str):
                    commands.append(arguments["command"])
    if commands:
        return commands
    text = _content_text(message.get("content"))
    return [block.strip() for block in FENCED_RE.findall(text)
            if block.strip()]


def _messages_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    return None


def _exit_status(data, messages):
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict) \
                and isinstance(info.get("exit_status"), str) \
                and info["exit_status"]:
            return info["exit_status"]
    for message in reversed(messages):
        if isinstance(message, dict):
            extra = message.get("extra")
            if isinstance(extra, dict) \
                    and isinstance(extra.get("exit_status"), str) \
                    and extra["exit_status"]:
                return extra["exit_status"]
    return "unknown"


def _patch_bytes(data, messages):
    candidates = []
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict):
            candidates += [info.get("patch"),
                           info.get("model_patch")]
        candidates.append(data.get("patch"))
    for message in reversed(messages):
        if isinstance(message, dict):
            extra = message.get("extra")
            if isinstance(extra, dict):
                candidates.append(extra.get("patch"))
    for candidate in candidates:
        if isinstance(candidate, str):
            return len(candidate.encode("utf-8"))
    return None


def truncate(command):
    """(shown, was_truncated); shown is at most 80 chars."""
    flat = " ".join(command.split())
    if len(flat) <= MAX_COMMAND_CHARS:
        return flat, False
    return flat[:MAX_COMMAND_CHARS - 3] + "...", True


def digest(name, data):
    """The 10 digest lines for one parsed trajectory."""
    messages = _messages_of(data)
    if messages is None:
        raise ValueError("no messages list found")
    steps = 0
    commands = []            # (step, command)
    longest = (0, None)      # (chars, message index)
    seen_observation = False
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "assistant":
            steps += 1
            for command in _commands_of(message):
                commands.append((steps, command))
        elif role in OBSERVATION_ROLES:
            # The first user message is the task text, not an
            # observation; it isn't measured or shown.
            if role == "user" and not seen_observation \
                    and steps == 0:
                seen_observation = True
                continue
            seen_observation = True
            size = len(_content_text(message.get("content")))
            if size > longest[0]:
                longest = (size, index)
    first_edit = None
    for step, command in commands:
        if EDIT_RE.search(command):
            first_edit = step
            break
    counts = Counter(" ".join(c.split()) for _, c in commands)
    repeated = {c: n for c, n in counts.items() if n > 1}
    extra_runs = sum(n - 1 for n in repeated.values())
    truncated_count = sum(
        1 for _, c in commands if truncate(c)[1])
    if repeated:
        top, top_n = max(repeated.items(),
                         key=lambda item: (item[1], item[0]))
        shown, _ = truncate(top)
        most = f"{shown} x{top_n}"
    else:
        most = "none"
    patch = _patch_bytes(data, messages)
    return [
        f"trajectory: {name}",
        f"steps: {steps}",
        f"commands: {len(commands)}",
        "first-edit step: "
            + (str(first_edit) if first_edit is not None
               else "none detected"),
        f"repeat commands: {len(repeated)} distinct repeated, "
            f"{extra_runs} extra runs",
        f"most repeated: {most}",
        "longest observation: "
            + (f"{longest[0]} chars at message {longest[1]}"
               if longest[1] is not None else "none"),
        f"exit status: {_exit_status(data, messages)}",
        "patch bytes: "
            + (str(patch) if patch is not None else "unknown"),
        f"commands truncated for display: {truncated_count}",
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print an exactly-10-line digest per "
                    "trajectory JSON file. No task text, no "
                    "command over 80 chars.")
    parser.add_argument("files", nargs="+",
                        help="trajectory JSON file(s)")
    args = parser.parse_args(argv)
    for name in args.files:
        path = Path(name)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"error: can't read {name} as JSON: {error}",
                  file=sys.stderr)
            return 2
        try:
            lines = digest(path.name, data)
        except ValueError as error:
            print(f"error: {name}: {error}", file=sys.stderr)
            return 2
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
