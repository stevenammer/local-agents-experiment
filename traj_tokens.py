#!/usr/bin/env python3
"""Sum token usage from a mini-swe-agent trajectory JSON.

Usage:
    python3 traj_tokens.py trajectory.json
    python3 traj_tokens.py --json traj-a.json traj-b.json

The trajectory is read permissively, because the exact wrapping
varies by version: the top level may be the message list itself,
or an object holding it under "messages", "trajectory", or
"history". A step is one assistant message, numbered from 1 in
the order they appear.

For each step this looks for a usage object at
message["extra"]["response"]["usage"], with "prompt_tokens" and
"completion_tokens" (the "input_tokens"/"output_tokens" spellings
also work). Those field names are UNVERIFIED: the howto
(MINI_METER_HOWTO.md, section d) confirms extra.response carries
the provider response dump, but it doesn't name the usage fields
inside it, and the "trajectory"/"history" wrappings above are
guesses too. Check one real trajectory and adjust if your
provider spells them differently. When it's there, the step's
prompt and completion
tokens are printed and summed. Three cases are kept distinct,
because they mean different things:

- Every step has usage: the totals are the run's totals.
- Some steps have it and some don't: the totals cover only the
  steps that reported, and the report says so plainly. Treating a
  missing step as zero would understate the run without a trace.
- No step has it (or there are no assistant messages at all):
  the report says there's no usage data, rather than printing
  zeros that look like a free run.

A usage value that isn't a non-negative integer is an error, not
a zero. The exit code is 0 when the file was read, usage or not,
and 2 when it can't be read or parsed.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys

MESSAGE_KEYS = ("messages", "trajectory", "history")


def find_messages(data):
    """The message list inside a trajectory, or raise ValueError."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in MESSAGE_KEYS:
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a message list (looked for a top-level list, or "
        + ", ".join(MESSAGE_KEYS) + ")")


def _token_count(usage, *names):
    for name in names:
        if name in usage:
            value = usage[name]
            if (isinstance(value, bool) or not isinstance(value, int)
                    or value < 0):
                raise ValueError(
                    f"usage {name} must be a non-negative integer: "
                    f"{value!r}")
            return value
    return None


def step_usage(message):
    """(prompt, completion) for one assistant message, or None.

    None means the message carries no usage object at all. A usage
    object that's present but missing a count is an error, since
    half a record shouldn't quietly become a partial sum.
    """
    if not isinstance(message, dict):
        return None
    extra = message.get("extra")
    if not isinstance(extra, dict):
        return None
    response = extra.get("response")
    if not isinstance(response, dict):
        return None
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None
    prompt = _token_count(usage, "prompt_tokens", "input_tokens")
    completion = _token_count(usage, "completion_tokens", "output_tokens")
    if prompt is None or completion is None:
        raise ValueError(
            f"usage object is missing a token count: {usage!r}")
    return prompt, completion


def summarize(data):
    """Per-step usage and totals for one trajectory.

    Steps without usage carry None counts; totals sum only the
    steps that reported, and "steps_with_usage" says how many
    those were, so a partial total can't pass for a full one.
    """
    messages = find_messages(data)
    steps = []
    for message in messages:
        if not (isinstance(message, dict)
                and message.get("role") == "assistant"):
            continue
        usage = step_usage(message)
        steps.append({
            "step": len(steps) + 1,
            "prompt_tokens": usage[0] if usage else None,
            "completion_tokens": usage[1] if usage else None,
        })
    reported = [step for step in steps
                if step["prompt_tokens"] is not None]
    return {
        "steps": steps,
        "assistant_steps": len(steps),
        "steps_with_usage": len(reported),
        "prompt_tokens": sum(s["prompt_tokens"] for s in reported),
        "completion_tokens": sum(s["completion_tokens"] for s in reported),
        "total_tokens": sum(s["prompt_tokens"] + s["completion_tokens"]
                            for s in reported),
    }


def format_report(path, summary):
    if summary["assistant_steps"] == 0:
        return f"{path}: no assistant messages, so no usage data"
    if summary["steps_with_usage"] == 0:
        return (f"{path}: no usage data "
                f"({summary['assistant_steps']} assistant steps, "
                "none carries extra.response.usage)")
    lines = [f"{path}:"]
    for step in summary["steps"]:
        if step["prompt_tokens"] is None:
            lines.append(f"  step {step['step']}: no usage reported")
        else:
            lines.append(
                f"  step {step['step']}: "
                f"prompt {step['prompt_tokens']}, "
                f"completion {step['completion_tokens']}")
    lines.append(
        f"  total: prompt {summary['prompt_tokens']}, "
        f"completion {summary['completion_tokens']}, "
        f"all {summary['total_tokens']}")
    missing = summary["assistant_steps"] - summary["steps_with_usage"]
    if missing:
        lines.append(
            f"  note: {missing} of {summary['assistant_steps']} steps "
            "reported no usage, so the total is partial")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Sum token usage from mini-swe-agent trajectories.")
    parser.add_argument("files", nargs="+", help="trajectory JSON files")
    parser.add_argument("--json", action="store_true",
                        help="print summaries as JSON")
    args = parser.parse_args(argv)

    summaries = {}
    status = 0
    for path in args.files:
        try:
            with open(path, encoding="utf-8") as handle:
                summaries[path] = summarize(json.load(handle))
        except (OSError, ValueError) as error:
            print(f"error: {path}: {error}", file=sys.stderr)
            status = 2
    if args.json:
        print(json.dumps(summaries, indent=2))
    else:
        for path, summary in summaries.items():
            print(format_report(path, summary))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
