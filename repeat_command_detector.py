#!/usr/bin/env python3
"""Find commands an agent ran 3 or more times in a trajectory.

Usage:
    python3 repeat_command_detector.py run.traj.json
    python3 repeat_command_detector.py run.traj.json \\
        --min-count 4 --json

A repeat is the same command string, compared exactly after
stripping leading and trailing whitespace. Internal spacing
isn't normalized and near-duplicates (same command, different
flag, different file) don't count, because loosening that
would need a judgment call about what counts as the same
command, and an exact repeat is the clear loop signal. The
flip side is stated plainly: a loop that tweaks one character
each time won't show up here.

A step is one assistant message, numbered from 1, the counting
run_summary.py already uses. If one message carries the same
command twice, both occurrences count and the step number
appears twice in its list.

Assumed trajectory shape, following step_trace.py and
empty_patch_guard.py: a JSON object with a "messages" list
(or "trajectory" / "history", or a bare list), assistant
commands under extra.actions[].command. Variants also handled,
each UNTESTED against a real capture: tool_calls entries (a
direct "command", or function.arguments as a JSON string or
object holding "command"), and a fenced bash/sh block in the
assistant content when there's no structured action. Real
trajectories are NOT OPENED here.

No task text is printed. Commands are truncated to 200 chars
in the text report; the JSON report carries the same
truncation, so a long heredoc can't dump its whole body into
either output. Truncation is marked with "...".

Exit codes: 0 = no command ran --min-count or more times
Exit codes: 1 = at least one repeated command found
Exit codes: 2 = bad input (unreadable file, no messages list, --min-count below 2)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DISPLAY_LIMIT = 200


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
    action_commands = []
    extra = message.get("extra")
    if isinstance(extra, dict) and isinstance(extra.get("actions"), list):
        for action in extra["actions"]:
            if isinstance(action, dict):
                for key in ("command", "cmd"):
                    if isinstance(action.get(key), str):
                        action_commands.append(action[key])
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
        commands = action_commands  # tool_calls first, else actions, never both
    if not commands:
        for block in re.findall(
                r"```(?:bash|sh|shell)?\s*\n(.*?)```",
                message_text(message), re.DOTALL):
            if block.strip():
                commands.append(block.strip())
    return commands


def _display(command):
    flat = command.replace("\n", "\\n")
    if len(flat) > DISPLAY_LIMIT:
        return flat[:DISPLAY_LIMIT] + "..."
    return flat


def find_repeats(data, min_count=3):
    """Repeated commands: [{command, count, steps}, ...].

    Sorted by count descending, then first step ascending.
    """
    messages = messages_of(data)
    steps_by_command = {}
    step = 0
    for message in messages:
        if not isinstance(message, dict) \
                or message.get("role") != "assistant":
            continue
        step += 1
        for command in commands_of(message):
            key = command.strip()
            if key:
                steps_by_command.setdefault(key, []).append(step)
    repeats = [
        {"command": _display(command),
         "count": len(steps),
         "steps": steps}
        for command, steps in steps_by_command.items()
        if len(steps) >= min_count]
    repeats.sort(key=lambda hit: (-hit["count"], hit["steps"][0]))
    return repeats


def format_report(repeats, min_count):
    if not repeats:
        return (f"no command ran {min_count} or more times\n")
    lines = [f"{len(repeats)} command(s) ran {min_count} or "
             "more times:"]
    for hit in repeats:
        steps = ", ".join(str(step) for step in hit["steps"])
        lines.append(f"  x{hit['count']} at steps {steps}: "
                     f"{hit['command']}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Find commands run 3 or more times in a "
                    "trajectory (exact repeats, loop signal).")
    parser.add_argument("trajectory", help="trajectory JSON file")
    parser.add_argument("--min-count", type=int, default=3,
                        help="repeat threshold (default 3)")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    if args.min_count < 2:
        print("error: --min-count must be at least 2",
              file=sys.stderr)
        return 2
    try:
        data = json.loads(
            Path(args.trajectory).read_text(encoding="utf-8"))
        repeats = find_repeats(data, args.min_count)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(
            {"min_count": args.min_count, "repeats": repeats},
            indent=2))
    else:
        sys.stdout.write(format_report(repeats, args.min_count))
    return 1 if repeats else 0


if __name__ == "__main__":
    sys.exit(main())
