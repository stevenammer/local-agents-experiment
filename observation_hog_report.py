#!/usr/bin/env python3
"""Top 5 observations by length per trajectory, and their commands.

Usage:
    python3 observation_hog_report.py run.traj.json
    python3 observation_hog_report.py a.json b.json --top 5
    python3 observation_hog_report.py run.traj.json --json

An observation is a user, tool, observation, or environment
message, except the first user message before any assistant
reply, which is the task prompt and isn't counted. That's the
convention step_trace.py uses; obs_sizes.py counts user
messages only, so the two tools can disagree on a trajectory
that uses tool-role observations, and this one follows
step_trace.py. Steps are numbered by observation ordinal from
1, the way both earlier tools number them, so a step here is
an observation count, not an assistant count.

Length is total chars: the shown content length plus
elided_chars when the observation is JSON in the truncated
output_head/output_tail form obs_sizes.py handles, so a
truncated observation still ranks by roughly its original
size. Shown and elided are reported separately alongside the
total, because the total is an approximation (JSON escaping
makes it inexact) and shouldn't be quoted as exact.

The producing command is the last command on the most recent
assistant message before the observation, truncated to its
first 80 chars. If there's no assistant message before it, or
that message carries no command, the report says so instead
of guessing. If an assistant message carried several
commands, only the last is named, which can misattribute an
observation that came from an earlier one; that's UNTESTED
against real captures, where the usual shape is one command
per step.

Assumed trajectory shape, following step_trace.py and
empty_patch_guard.py: a JSON object with a "messages" list
(or "trajectory" / "history", or a bare list), content as a
string or a list of text parts, assistant commands under
extra.actions[].command. Variants also handled, each UNTESTED
against a real capture: tool_calls entries (a direct
"command", or function.arguments as a JSON string or object
holding "command"), and a fenced bash/sh block in the
assistant content when there's no structured action. Real
trajectories are NOT OPENED here.

No task text is printed: observation contents never appear,
only their lengths, and commands are cut at 80 chars.

Exit codes: 0 = report printed for every trajectory given
Exit codes: 2 = bad input (unreadable file, no messages list, --top below 1)

This is a measuring tool, not a gate, so big observations
don't change the exit code.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
COMMAND_LIMIT = 80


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


def _elided_chars(text):
    try:
        parsed = json.loads(text)
    except ValueError:
        return 0
    if isinstance(parsed, dict):
        value = parsed.get("elided_chars")
        if isinstance(value, int) and not isinstance(value, bool) \
                and value > 0:
            return value
    return 0


def top_observations(data, top=5):
    """The top observations by total chars, biggest first.

    Each entry: step (observation ordinal), total_chars,
    shown_chars, elided_chars, command (first 80 chars, or
    None when no producing command was found).
    """
    messages = messages_of(data)
    observations = []
    last_command = None
    seen_assistant = False
    seen_first_user = False
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "assistant":
            seen_assistant = True
            commands = commands_of(message)
            last_command = commands[-1] if commands else None
            continue
        if role not in OBSERVATION_ROLES:
            continue
        if role == "user" and not seen_first_user \
                and not seen_assistant:
            seen_first_user = True
            continue
        seen_first_user = True
        text = message_text(message)
        elided = _elided_chars(text)
        observations.append({
            "step": len(observations) + 1,
            "total_chars": len(text) + elided,
            "shown_chars": len(text),
            "elided_chars": elided,
            "command": last_command[:COMMAND_LIMIT]
                       if last_command else None,
        })
    observations.sort(
        key=lambda obs: (-obs["total_chars"], obs["step"]))
    return observations[:top]


def format_report(path, hogs):
    lines = [f"{path}: top {len(hogs)} observation(s) by length"]
    if not hogs:
        lines.append("  no observations found")
    for obs in hogs:
        command = obs["command"] \
            if obs["command"] is not None else "(no command found)"
        lines.append(
            f"  step {obs['step']}: {obs['total_chars']} chars "
            f"(shown {obs['shown_chars']}, "
            f"elided {obs['elided_chars']}) from: {command}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Top observations by length per trajectory, "
                    "with step number and producing command "
                    "(first 80 chars).")
    parser.add_argument("trajectories", nargs="+",
                        help="trajectory JSON file(s)")
    parser.add_argument("--top", type=int, default=5,
                        help="observations per trajectory "
                             "(default 5)")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    if args.top < 1:
        print("error: --top must be at least 1", file=sys.stderr)
        return 2
    results = []
    for path in args.trajectories:
        try:
            data = json.loads(
                Path(path).read_text(encoding="utf-8"))
            hogs = top_observations(data, args.top)
        except (OSError, ValueError) as error:
            print(f"error: {path}: {error}", file=sys.stderr)
            return 2
        results.append({"path": path, "top": hogs})
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for result in results:
            sys.stdout.write(
                format_report(result["path"], result["top"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
