#!/usr/bin/env python3
"""Per-step observation sizes for one trajectory, vs a window.

Usage:
    python3 step_trace.py trajectory.json --window-tokens 65536
    python3 step_trace.py trajectory.json --window-tokens 65536 \\
        --chars-per-token 4 --per-step-overhead-tokens 200

Assumed trajectory shape, stated plainly because it isn't
guaranteed: a JSON object with a "messages" list, where each
message is an object with "role" and "content". Content may be a
string, or a list of parts (strings, or objects with a "text" or
"content" string), which is how some chat formats store it. A
top-level list of messages is also accepted, as are "trajectory"
and "history" keys in place of "messages", defensively. If none
of those is found, the tool says so and exits 2 rather than
guessing at some other shape.

A step here is one observation message: role "user", "tool",
"observation", or "environment". The first user message before
any assistant reply is treated as the task prompt, not an
observation; its estimated tokens count as prompt overhead
instead (use --include-first-user to count it as step 1, or
--prompt-overhead-tokens to add a known overhead on top, for
example a system prompt that isn't in the file). System messages
aren't observations and aren't counted at all, so if the system
prompt matters, pass it through --prompt-overhead-tokens.
Assistant replies aren't counted either unless
--per-step-overhead-tokens is given, so without it the crossing
step is optimistic: the real run filled up sooner. That caveat
comes straight from overflow_budget.py, whose math this reuses
(copied alongside this file from queue 9 so the import works
standalone): tokens_for_chars converts each observation at
chars per token, rounded up, and analyze finds the first step
where the cumulative total goes over the window.

Token numbers are estimates, labeled as estimates in the output:
chars divided by --chars-per-token (default 4, the usual rough
rule). They aren't tokenizer counts and shouldn't be quoted as
if they were.

Exit codes: 0 on success, even when the window is crossed,
since this is a measuring tool and not a gate. 2 on bad input.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from overflow_budget import analyze, tokens_for_chars

OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
MESSAGE_KEYS = ("messages", "trajectory", "history")


def messages_of(data):
    """The message list from a parsed trajectory, or raise."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in MESSAGE_KEYS:
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a messages list: expected a JSON object "
        "with a messages (or trajectory, or history) list, or "
        "a top-level list of messages")


def message_text(message):
    """Text of one message, defensively. '' when there's none."""
    if isinstance(message, str):
        return message
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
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
    if isinstance(content, dict):
        for key in ("text", "content"):
            if isinstance(content.get(key), str):
                return content[key]
    return ""


def observation_sizes(messages, include_first_user=False):
    """(prompt_chars, [observation chars per step]).

    The first user message before any assistant reply is the
    task prompt unless include_first_user is set.
    """
    prompt_chars = 0
    sizes = []
    seen_assistant = False
    seen_first_user = False
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "assistant":
            seen_assistant = True
            continue
        if role not in OBSERVATION_ROLES:
            continue
        chars = len(message_text(message))
        if role == "user" and not seen_first_user \
                and not seen_assistant \
                and not include_first_user:
            prompt_chars = chars
            seen_first_user = True
            continue
        seen_first_user = True
        sizes.append(chars)
    return prompt_chars, sizes


def trace(data, window_tokens, chars_per_token=4.0,
          prompt_overhead_tokens=0, per_step_overhead_tokens=0,
          include_first_user=False):
    """Per-step estimates and the crossing step. Pure function."""
    messages = messages_of(data)
    prompt_chars, sizes = observation_sizes(
        messages, include_first_user)
    prompt_estimate = tokens_for_chars(prompt_chars,
                                       chars_per_token)
    overhead = prompt_overhead_tokens + prompt_estimate
    result = analyze(
        sizes, chars_per_token, window_tokens,
        prompt_overhead_tokens=overhead,
        per_step_overhead_tokens=per_step_overhead_tokens)
    rows = []
    cumulative = overhead
    for step, chars in enumerate(sizes, start=1):
        estimate = tokens_for_chars(chars, chars_per_token) \
            + per_step_overhead_tokens
        cumulative += estimate
        rows.append({
            "step": step,
            "chars": chars,
            "estimated_tokens": estimate,
            "cumulative_estimated_tokens": cumulative,
            "crosses_window": cumulative > window_tokens,
        })
    return {
        "window_tokens": window_tokens,
        "chars_per_token": chars_per_token,
        "prompt_chars": prompt_chars,
        "prompt_estimated_tokens": prompt_estimate,
        "extra_prompt_overhead_tokens": prompt_overhead_tokens,
        "per_step_overhead_tokens": per_step_overhead_tokens,
        "rows": rows,
        "crossing_step": result["overflow_step"],
        "steps_fit": result["steps_fit"],
    }


def format_report(result):
    lines = [
        f"window {result['window_tokens']} tokens; token "
        f"numbers are estimates at "
        f"{result['chars_per_token']:g} chars per token, not "
        f"tokenizer counts",
        f"task prompt: {result['prompt_chars']} chars, about "
        f"{result['prompt_estimated_tokens']} estimated tokens, "
        f"counted as overhead"
        + (f", plus {result['extra_prompt_overhead_tokens']} "
           f"extra overhead tokens given on the command line"
           if result["extra_prompt_overhead_tokens"] else ""),
        "step  obs chars  est tokens  cumulative est",
    ]
    for row in result["rows"]:
        marker = "  <- crosses window" \
            if row["crosses_window"] and \
            row["step"] == result["crossing_step"] else ""
        lines.append(
            f"{row['step']:<6}{row['chars']:<11}"
            f"{row['estimated_tokens']:<12}"
            f"{row['cumulative_estimated_tokens']}{marker}")
    if not result["rows"]:
        lines.append("no observation messages found")
    crossing = result["crossing_step"]
    if crossing is None:
        lines.append(
            "cumulative estimate never crosses the window in "
            f"{len(result['rows'])} step(s)")
    elif crossing == 0:
        lines.append(
            "the prompt overhead alone is already over the "
            "window, before step 1")
    else:
        lines.append(
            f"cumulative estimate first crosses the window at "
            f"step {crossing}; {result['steps_fit']} step(s) "
            f"fit before it")
    if not result["per_step_overhead_tokens"]:
        lines.append(
            "note: assistant replies aren't counted, so the "
            "real run filled up sooner than this estimate")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Per-step observation token estimates for "
                    "one trajectory, and where they cross a "
                    "context window.")
    parser.add_argument("trajectory", help="trajectory JSON file")
    parser.add_argument("--window-tokens", type=int, required=True,
                        help="context window size in tokens")
    parser.add_argument("--chars-per-token", type=float,
                        default=4.0,
                        help="chars per token estimate "
                             "(default 4)")
    parser.add_argument("--prompt-overhead-tokens", type=int,
                        default=0,
                        help="extra tokens already used before "
                             "step 1, on top of the task prompt "
                             "estimate")
    parser.add_argument("--per-step-overhead-tokens", type=int,
                        default=0,
                        help="extra estimated tokens per step, "
                             "for example the assistant reply")
    parser.add_argument("--include-first-user",
                        action="store_true",
                        help="count the first user message as "
                             "step 1 instead of task prompt "
                             "overhead")
    args = parser.parse_args(argv)
    try:
        data = json.loads(
            Path(args.trajectory).read_text(encoding="utf-8"))
        result = trace(
            data, args.window_tokens,
            chars_per_token=args.chars_per_token,
            prompt_overhead_tokens=args.prompt_overhead_tokens,
            per_step_overhead_tokens=
            args.per_step_overhead_tokens,
            include_first_user=args.include_first_user)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(format_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
