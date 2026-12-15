#!/usr/bin/env python3
"""When does a run's context overflow, and what does truncation buy?

Usage:
    python3 overflow_budget.py 1200 48000 900000 \\
        --window-tokens 32768 --chars-per-token 3.5 \\
        --prompt-overhead-tokens 1500 --truncate-chars 4000
    python3 overflow_budget.py --sizes-file sizes.txt \\
        --window-tokens 32768 --chars-per-token 3.5
    python3 overflow_budget.py 1200 48000 --window-tokens 32768 --json

The sizes are observation sizes in chars, one per step, in order.
The model is deliberately simple, and it's worth saying what it
doesn't count: context starts at the prompt overhead (system
prompt, task text, tool definitions, whatever is there before
step 1), and each step adds that step's observation, converted at
chars per token and rounded up per observation. Assistant replies
aren't counted unless you pass --per-step-overhead-tokens, so
without it the overflow step is optimistic: the real run fills up
sooner. A step fits when the running total is at or under the
window; overflow is the first step that pushes it over. If the
prompt overhead alone is over the window, the overflow step is 0,
meaning it never had a chance.

With --truncate-chars N, every observation is capped at N chars
before conversion, and the report says how many more steps fit
than without the cap. That's an upper bound on what truncation
buys: a real truncated observation still carries its head, tail,
and warning text, and none of that is modeled here. Steps bought
counts steps that fit, so if neither version overflows inside the
given list, it reports 0 bought even though truncation saved
tokens; the token saving is printed either way.

obs_sizes.py (queue 8) is where the inputs come from: it measures
observation sizes in a trajectory and estimates chars per token
from usage. Its helpers (messages_of, message_text, analyze) were
considered for reuse, but they parse trajectories, and this tool
takes sizes that are already measured. Importing across queue
directories would also break running this file on its own, so it
is standalone on purpose and takes plain numbers instead.

Exit codes: 0 on success, even when overflow is predicted, since
this is a measuring tool and not a gate. 2 on bad input (argparse
errors included), with the reason on stderr.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def _check_int(name, value, minimum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}, "
                         f"got {value}")
    return value


def tokens_for_chars(chars, chars_per_token):
    """Tokens for one observation, rounded up. Never negative."""
    _check_int("chars", chars, 0)
    if not _is_positive_number(chars_per_token):
        raise ValueError("chars_per_token must be a positive number, "
                         f"got {chars_per_token!r}")
    return math.ceil(chars / chars_per_token)


def _is_positive_number(value):
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value) and value > 0)


def _run(sizes, chars_per_token, window_tokens, prompt_overhead_tokens,
         per_step_overhead_tokens):
    """One pass over the sizes. Returns the overflow facts."""
    total = prompt_overhead_tokens
    if total > window_tokens:
        return {"overflow_step": 0, "steps_fit": 0,
                "total_tokens": total,
                "headroom_tokens": window_tokens - total}
    overflow_step = None
    steps_fit = 0
    for step, chars in enumerate(sizes, start=1):
        total += (tokens_for_chars(chars, chars_per_token)
                  + per_step_overhead_tokens)
        if total > window_tokens:
            overflow_step = step
            break
        steps_fit = step
    return {"overflow_step": overflow_step,
            "steps_fit": steps_fit,
            "total_tokens": total,
            "headroom_tokens": window_tokens - total}


def analyze(sizes, chars_per_token, window_tokens,
            prompt_overhead_tokens=0, truncate_chars=None,
            per_step_overhead_tokens=0):
    """Overflow step for a size list, with and without truncation.

    sizes is a list of observation sizes in chars, in step order.
    Steps are 1-based. overflow_step is None when every step
    fits, and 0 when the prompt overhead alone exceeds the
    window. When truncate_chars is given, the result also carries
    the truncated run, steps_bought (extra steps that fit), and
    tokens_saved across the whole list, since that's the saving
    on offer if the run lived that long. Raises ValueError on
    bad inputs.
    """
    sizes = list(sizes)
    for chars in sizes:
        _check_int("observation size", chars, 0)
    if not _is_positive_number(chars_per_token):
        raise ValueError("chars_per_token must be a positive number, "
                         f"got {chars_per_token!r}")
    _check_int("window_tokens", window_tokens, 1)
    _check_int("prompt_overhead_tokens", prompt_overhead_tokens, 0)
    _check_int("per_step_overhead_tokens", per_step_overhead_tokens, 0)
    if truncate_chars is not None:
        _check_int("truncate_chars", truncate_chars, 0)

    result = {
        "steps": len(sizes),
        "chars_per_token": chars_per_token,
        "window_tokens": window_tokens,
        "prompt_overhead_tokens": prompt_overhead_tokens,
        "per_step_overhead_tokens": per_step_overhead_tokens,
        **_run(sizes, chars_per_token, window_tokens,
               prompt_overhead_tokens, per_step_overhead_tokens),
        "truncated": None,
    }
    if truncate_chars is not None:
        capped = [min(chars, truncate_chars) for chars in sizes]
        truncated = _run(capped, chars_per_token, window_tokens,
                         prompt_overhead_tokens,
                         per_step_overhead_tokens)
        tokens_saved = sum(
            tokens_for_chars(chars, chars_per_token)
            - tokens_for_chars(capped_chars, chars_per_token)
            for chars, capped_chars in zip(sizes, capped))
        result["truncated"] = {
            "truncate_chars": truncate_chars,
            **truncated,
            "steps_bought": (truncated["steps_fit"]
                             - result["steps_fit"]),
            "tokens_saved": tokens_saved,
        }
    return result


def _overflow_text(run, steps):
    if run["overflow_step"] is None:
        return f"no overflow in {steps} steps"
    if run["overflow_step"] == 0:
        return "overflows before step 1 (prompt overhead alone)"
    return f"overflows at step {run['overflow_step']}"


def format_report(result):
    lines = [
        f"window {result['window_tokens']} tokens, prompt "
        f"overhead {result['prompt_overhead_tokens']}, "
        f"{result['chars_per_token']} chars/token, "
        f"{result['steps']} observations",
        f"  plain: {_overflow_text(result, result['steps'])}; "
        f"{result['steps_fit']} steps fit, headroom "
        f"{result['headroom_tokens']} tokens",
    ]
    truncated = result["truncated"]
    if truncated is not None:
        lines.append(
            f"  truncate at {truncated['truncate_chars']} chars: "
            f"{_overflow_text(truncated, result['steps'])}; "
            f"{truncated['steps_fit']} steps fit, "
            f"{truncated['steps_bought']} "
            f"step{'' if truncated['steps_bought'] == 1 else 's'} "
            f"bought, "
            f"{truncated['tokens_saved']} tokens saved over the "
            f"whole list")
    return "\n".join(lines) + "\n"


def parse_sizes_text(text):
    """Sizes from text: integers separated by spaces or commas."""
    sizes = []
    for token in text.replace(",", " ").split():
        try:
            sizes.append(int(token))
        except ValueError:
            raise ValueError(f"not an observation size: {token!r}")
    return sizes


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compute the step at which observation sizes "
                    "overflow a context window, and how many "
                    "steps a truncation limit buys.")
    parser.add_argument("sizes", nargs="*", type=int,
                        help="observation sizes in chars, in order")
    parser.add_argument("--sizes-file",
                        help="file of sizes, separated by spaces, "
                             "commas, or newlines")
    parser.add_argument("--window-tokens", type=int, required=True,
                        help="context window size in tokens")
    parser.add_argument("--chars-per-token", type=float, default=4.0,
                        help="chars per token estimate (default 4.0; "
                             "obs_sizes.py can measure it)")
    parser.add_argument("--prompt-overhead-tokens", type=int, default=0,
                        help="tokens already used before step 1")
    parser.add_argument("--per-step-overhead-tokens", type=int,
                        default=0,
                        help="extra tokens per step, e.g. the "
                             "assistant reply (default 0)")
    parser.add_argument("--truncate-chars", type=int, default=None,
                        help="cap each observation at this many "
                             "chars and report steps bought")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    args = parser.parse_args(argv)
    try:
        sizes = list(args.sizes)
        if args.sizes_file:
            sizes += parse_sizes_text(
                Path(args.sizes_file).read_text(encoding="utf-8"))
        result = analyze(
            sizes, args.chars_per_token, args.window_tokens,
            prompt_overhead_tokens=args.prompt_overhead_tokens,
            truncate_chars=args.truncate_chars,
            per_step_overhead_tokens=args.per_step_overhead_tokens)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
