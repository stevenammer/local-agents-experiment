#!/usr/bin/env python3
"""Find the submit step in a trajectory and what ran before it.

Usage:
    python3 submit_flow_probe.py run.traj.json
    python3 submit_flow_probe.py run.traj.json --json

It reports the step where the agent submitted, how many steps
came before it, and whether a test command ran in the 5 steps
immediately before the submit step (the submit step itself
doesn't count; its command isn't a test run). A step is one
assistant message, numbered from 1, which is the counting
run_summary.py already uses for its steps field.

Assumed trajectory shape, following step_trace.py,
run_summary.py, and empty_patch_guard.py: a JSON object with a
"messages" list (or "trajectory" / "history", or a bare list),
an optional "info" object with "exit_status", and assistant
commands under extra.actions[].command. Variants also handled,
each UNTESTED against a real capture: tool_calls entries (a
direct "command", or function.arguments as a JSON string or
object holding "command"), and a fenced bash/sh block in the
assistant content when there's no structured action. Real
trajectories are NOT OPENED here; the submit conventions below
come from VERIFY_SUBMIT_FLOW.md (queue 10), which read the
mini-swe-agent source, plus doc33's reported exit_status
values as empty_patch_guard.py records them.

Submit detection, strongest evidence first, following
VERIFY_SUBMIT_FLOW.md: a run submits when a command's output
starts with the sentinel line
COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT and the command exits 0,
and the harness then records exit_status "Submitted". So:

1. An observation whose first line (after leading whitespace)
   is the sentinel. If the observation is JSON with "output"
   and "returncode" fields, the sentinel must be the first
   line of "output" and returncode must be 0; a non-zero
   returncode means that attempt didn't submit. The submit
   step is the assistant step that produced the observation.
2. A message whose extra.exit_status is "Submitted" (the exit
   message the harness appends). The submit step is the last
   assistant step before it.
3. An assistant command that echoes or printfs the sentinel as
   its own command segment, with no following observation
   proving it failed. Merely mentioning the sentinel (grepping
   for it, writing it into a file) doesn't count; the old
   substring check called both of those a submit. If several
   match, the last one wins, since earlier ones may have
   failed quietly.
4. info.exit_status starting with "Submitted" and nothing else to
   pin a step on. Then submit_step is null, steps_before is
   the total assistant step count, and the test window is the
   last 5 assistant steps. That's labeled info_only in the
   output so it isn't mistaken for a pinpointed step.

A test command is a command matching a known test runner:
pytest, python -m pytest/unittest, python test_*.py or
*_test.py, unittest, tox, nox, nose2, npm/yarn/pnpm/bun/deno
test, jest, vitest, mocha, make test/check (including
make -C dir test), go test, cargo test, mvn test, gradle or
gradlew test, rspec, phpunit, ctest, or a run_tests script.
Just reading or mentioning one doesn't count: a segment that
starts with echo, cat, grep, and friends is skipped, so
"echo pytest" and "cat pytest.ini" aren't test runs. The list
is a heuristic and it's UNTESTED against real command logs; a
runner it doesn't know reads as no test ran.

No task text is printed. Matched test commands are truncated
to 80 chars with control characters escaped, so a command
can't forge extra report lines. A returncode that isn't a
whole number (text, float, bool) doesn't prove a submit, and
neither does an exit_status that merely contains the word
submit somewhere ("NotSubmittedError" isn't a submit).

Exit codes: 0 = a submit was found (any evidence level above)
Exit codes: 1 = no submit found in the trajectory
Exit codes: 2 = bad input (unreadable file, no messages list)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SENTINEL = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
TEST_PATTERNS = (
    r"\bpytest\b",
    r"\bpython3?\s+-m\s+(pytest|unittest)\b",
    r"\bpython3?\s+(?:\S*/)?(test_\S+|\S+_test)\.py\b",
    r"\bunittest\b",
    r"\btox\b",
    r"\bnose2?\b",
    r"\b(npm|yarn|pnpm|bun|deno)\s+(run\s+)?test\b",
    r"\b(jest|vitest|mocha|rspec|ctest|phpunit|nox)\b",
    r"\bmake\s+(?:-\S+\s+\S+\s+)*(test|check)\b",
    r"\bgo\s+test\b",
    r"\bcargo\s+test\b",
    r"\bmvn\s+.*\btest\b",
    r"\bgradlew?\s+.*\btest\b",
    r"(?:^|\s)(?:\./)?gradlew\s+.*\btest\b",
    r"(?:^|\s)(?:\./)?run_tests?\b",
)
TEST_RE = re.compile("|".join(TEST_PATTERNS))
# Segments that only mention a runner. "cat test_x.py" never
# counted, but "cat pytest.ini" and "echo pytest" did.
MENTION_RE = re.compile(
    r"^\s*(?:echo|printf|cat|grep|rg|head|tail|less|more|ls|"
    r"which|type|command\s+-v)\b")
# The sentinel has to be the whole echo argument, not a word in
# a sentence being echoed. A quoted printf format before it is
# allowed: printf '%s\\n' SENTINEL.
SENTINEL_COMMAND_RE = re.compile(
    r"(?:^|[;&|\n])\s*(?:echo|printf)\s+"
    r"(?:'[^']*'\s+|\"[^\"]*\"\s+)?"
    r"['\"]?" + re.escape(SENTINEL)
    + r"(?:\\n)?['\"]?\s*(?=$|[;&|\n])")


def is_test_command(command):
    """True when a segment runs a test, not just mentions one."""
    for segment in re.split(r"&&|\|\||;|\n", command):
        if MENTION_RE.match(segment):
            continue
        if TEST_RE.search(segment):
            return True
    return False


def _clean_command(command):
    cleaned = "".join(
        char if char.isprintable() else f"\\x{ord(char):02x}"
        for char in command)
    return cleaned[:80]


def messages_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        present = [key for key in ("messages", "trajectory",
                                   "history")
                   if isinstance(data.get(key), list)]
        if len(present) > 1 and any(
                data[key] != data[present[0]]
                for key in present[1:]):
            raise ValueError(
                "the trajectory carries disagreeing message "
                f"lists under {', '.join(present)}, so which "
                "one is real can't be guessed")
        if present:
            return data[present[0]]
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


def _sentinel_observation(text):
    """True/False/None: sentinel submit, proven failure, neither.

    None means the observation says nothing either way.
    """
    output, returncode = text, None
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("output"), str):
        output = parsed["output"]
        returncode = parsed.get("returncode")
    lines = output.lstrip().splitlines()
    if not lines or lines[0].strip() != SENTINEL:
        return None
    if returncode is not None:
        # Only a whole-number 0 proves the submit ran. Text,
        # float, and bool returncodes used to slip past the
        # isinstance check and read as a clean submit.
        if isinstance(returncode, bool) \
                or not isinstance(returncode, int) \
                or returncode != 0:
            return False
    return True


def probe(data):
    """Submit step, steps before it, and the test-window check."""
    messages = messages_of(data)
    info = data.get("info") if isinstance(data, dict) else None
    exit_status = info.get("exit_status") \
        if isinstance(info, dict) else None
    if not isinstance(exit_status, str):
        exit_status = None

    step_commands = []  # index step-1 -> [command, ...]
    submit_step = None
    source = None
    sentinel_command_steps = []
    failed_command_steps = set()
    last_step = 0
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError(
                "a message in the trajectory isn't an object, "
                "so the step count can't be trusted")
        role = message.get("role")
        if role == "assistant":
            commands = commands_of(message)
            step_commands.append(commands)
            last_step = len(step_commands)
            if any(SENTINEL_COMMAND_RE.search(command)
                   for command in commands):
                sentinel_command_steps.append(last_step)
            continue
        extra = message.get("extra")
        if isinstance(extra, dict) \
                and isinstance(extra.get("exit_status"), str) \
                and extra["exit_status"].strip().lower() \
                == "submitted" \
                and submit_step is None and last_step:
            submit_step, source = last_step, "exit_message"
            continue
        if role in OBSERVATION_ROLES and last_step:
            verdict = _sentinel_observation(message_text(message))
            if verdict is True and submit_step is None:
                submit_step, source = last_step, "sentinel_output"
            elif verdict is False:
                failed_command_steps.add(last_step)

    total_steps = len(step_commands)
    if submit_step is None:
        live = [step for step in sentinel_command_steps
                if step not in failed_command_steps]
        if live:
            submit_step, source = live[-1], "sentinel_command"
    submitted = submit_step is not None
    if not submitted and exit_status and re.match(
            r"submitted\b", exit_status.strip(), re.IGNORECASE):
        submitted, source = True, "info_only"

    if submit_step is not None:
        steps_before = submit_step - 1
        window = list(range(max(1, submit_step - 5), submit_step))
    elif submitted:  # info_only: window is the last 5 steps
        steps_before = total_steps
        window = list(range(max(1, total_steps - 4),
                            total_steps + 1))
    else:
        steps_before = None
        window = []
    test_steps = [
        {"step": step,
         "command": _clean_command(command)}
        for step in window
        for command in step_commands[step - 1]
        if is_test_command(command)]
    return {
        "submitted": submitted,
        "submit_step": submit_step,
        "steps_before": steps_before,
        "total_steps": total_steps,
        "source": source,
        "exit_status": exit_status,
        "window_steps": window,
        "test_in_last_5": bool(test_steps),
        "test_steps": test_steps,
    }


def format_report(result):
    if not result["submitted"]:
        return (f"no submit found in {result['total_steps']} "
                f"assistant step(s); exit_status="
                f"{result['exit_status'] or 'unknown'}\n")
    if result["submit_step"] is None:
        lines = [
            "submitted, but the step can't be pinned down "
            "(info.exit_status only)",
            f"steps before submit: unknown, "
            f"{result['total_steps']} assistant step(s) total",
        ]
    else:
        lines = [
            f"submit step: {result['submit_step']} "
            f"(evidence: {result['source']})",
            f"steps before submit: {result['steps_before']} "
            f"of {result['total_steps']} assistant step(s)",
        ]
    if result["test_in_last_5"]:
        lines.append("test command in last 5 steps: yes")
        lines += [f"  step {hit['step']}: {hit['command']}"
                  for hit in result["test_steps"]]
    else:
        lines.append("test command in last 5 steps: no "
                     f"(window steps: "
                     f"{result['window_steps'] or 'none'})")
    return "\n".join(lines) + "\n"


def _no_duplicate_keys(pairs):
    """json object hook: duplicate keys are corrupt input."""
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(
                f"duplicate key {key!r} in the trajectory JSON")
        obj[key] = value
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Find the submit step in a trajectory and "
                    "whether a test command ran in the 5 steps "
                    "before it.")
    parser.add_argument("trajectory", help="trajectory JSON file")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    try:
        data = json.loads(
            Path(args.trajectory).read_text(encoding="utf-8-sig"),
            object_pairs_hook=_no_duplicate_keys)
        result = probe(data)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(format_report(result))
    return 0 if result["submitted"] else 1


if __name__ == "__main__":
    sys.exit(main())
