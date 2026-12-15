#!/usr/bin/env python3
"""Histogram observation sizes in mini-swe-agent trajectories.

Usage:
    python3 obs_sizes.py run.traj.json [more.json ...]
    python3 obs_sizes.py trajectories/ --threshold 20000
    python3 obs_sizes.py trajectories/ --json

An observation is a user message after the first user message
(the first is the instance prompt, not tool output). For each
observation this reports two sizes. shown_chars is the length of
the message content, which is what actually entered the context.
elided_chars comes from the observation JSON when it is in the
truncated output_head/output_tail form, and total_chars is
shown plus elided, an approximation of the original output size
(JSON escaping makes it inexact). The over-threshold list uses
total_chars, because a truncated observation is exactly the one
worth flagging even though its shown part is small. Steps are
numbered by observation ordinal, with the 0-based message index
kept alongside so a step can be found in the raw file.

The histogram uses fixed log-scale buckets, which is the right
shape for observation sizes: most are small, the ones that kill
context are orders of magnitude bigger.

Chars per token is estimated from usage when it exists. Between
two consecutive assistant steps, the prompt grows by roughly the
previous completion plus the observation in between, so:

    observation tokens ~= prompt_tokens[n] - prompt_tokens[n-1]
                          - completion_tokens[n-1]
    chars per token    ~= shown_chars / observation tokens

That is an estimate, labeled as one. It assumes the harness
appends the observation and the previous reply and nothing else,
which is UNTESTED against a real trajectory. Steps where the
arithmetic gives zero or negative tokens are skipped and
counted, not averaged in. The headline number is total shown
chars over total estimated tokens across usable steps, with the
per-step median alongside. When usage is missing, the estimate
is reported as unavailable, never guessed.

Trajectory shape follows the queue 7 fixtures (messages list,
extra.response.usage), which their README flags as modeled and
UNTESTED against a real file. A bare message list and a list
under "trajectory" or "history" are also accepted. Content given
as a list of parts is joined from its text parts.

Exit codes: 0 on success, 2 when an input cannot be read or has
no messages list. Over-threshold steps do not change the exit
code; this is a measuring tool, not a gate.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

BUCKET_EDGES = (0, 100, 1000, 10000, 100000)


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


def messages_of(data):
    """The messages list from a trajectory, or raise ValueError."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError("no messages list found")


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


def _usage(message):
    extra = message.get("extra")
    if isinstance(extra, dict):
        response = extra.get("response")
        if isinstance(response, dict):
            usage = response.get("usage")
            if isinstance(usage, dict):
                return usage
    return None


def analyze(data, threshold=10000):
    """Observation sizes and token estimate for one trajectory.

    Pure function. Returns observations (each with step,
    message_index, shown_chars, elided_chars, total_chars),
    histogram buckets, over_threshold steps, and the chars per
    token estimate or None.
    """
    messages = messages_of(data)
    observations = []
    # Assistant usages in order, each with the shown chars of the
    # observations seen since the previous assistant message.
    assistant = []
    pending_shown = 0
    seen_user = False
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "user":
            if not seen_user:
                seen_user = True
                continue
            text = message_text(message)
            elided = _elided_chars(text)
            entry = {
                "step": len(observations) + 1,
                "message_index": index,
                "shown_chars": len(text),
                "elided_chars": elided,
                "total_chars": len(text) + elided,
            }
            observations.append(entry)
            pending_shown += len(text)
        elif role == "assistant":
            assistant.append({"usage": _usage(message),
                              "shown_before": pending_shown})
            pending_shown = 0

    histogram = []
    for low, high in zip(BUCKET_EDGES, BUCKET_EDGES[1:] + (None,)):
        count = sum(1 for obs in observations
                    if obs["total_chars"] >= low
                    and (high is None or obs["total_chars"] < high))
        label = f"{low}+" if high is None else f"{low}-{high - 1}"
        histogram.append({"bucket": label, "count": count})

    ratios = []
    usable_chars = 0
    usable_tokens = 0
    skipped = 0
    for previous, current in zip(assistant, assistant[1:]):
        before, after = previous["usage"], current["usage"]
        if not before or not after:
            continue
        try:
            tokens = (int(after["prompt_tokens"])
                      - int(before["prompt_tokens"])
                      - int(before.get("completion_tokens", 0)))
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue
        shown = current["shown_before"]
        if tokens <= 0 or shown == 0:
            skipped += 1
            continue
        ratios.append(shown / tokens)
        usable_chars += shown
        usable_tokens += tokens
    estimate = None
    if ratios:
        estimate = {
            "chars_per_token": usable_chars / usable_tokens,
            "median_step_ratio": statistics.median(ratios),
            "steps_used": len(ratios),
            "steps_skipped": skipped,
        }
    return {
        "observations": observations,
        "histogram": histogram,
        "over_threshold": [obs for obs in observations
                           if obs["total_chars"] > threshold],
        "threshold": threshold,
        "chars_per_token": estimate,
        "assistant_steps": len(assistant),
    }


def format_report(path, result):
    obs = result["observations"]
    lines = [f"{path}: {len(obs)} observations, "
             f"{result['assistant_steps']} assistant steps"]
    lines.append("  histogram (total chars): "
                 + ", ".join(f"{b['bucket']}: {b['count']}"
                             for b in result["histogram"]))
    if obs:
        biggest = max(obs, key=lambda o: o["total_chars"])
        lines.append(
            f"  largest: step {biggest['step']} "
            f"(message {biggest['message_index']}) "
            f"total={biggest['total_chars']} "
            f"shown={biggest['shown_chars']} "
            f"elided={biggest['elided_chars']}")
    over = result["over_threshold"]
    lines.append(f"  over threshold {result['threshold']}: "
                 f"{len(over)}")
    for entry in over:
        lines.append(
            f"    step {entry['step']} "
            f"(message {entry['message_index']}) "
            f"total={entry['total_chars']} "
            f"shown={entry['shown_chars']} "
            f"elided={entry['elided_chars']}")
    estimate = result["chars_per_token"]
    if estimate:
        lines.append(
            f"  chars/token estimate: "
            f"{estimate['chars_per_token']:.2f} "
            f"(median step {estimate['median_step_ratio']:.2f}, "
            f"{estimate['steps_used']} steps used, "
            f"{estimate['steps_skipped']} skipped)")
    else:
        lines.append("  chars/token estimate: unavailable "
                     "(no usable usage deltas)")
    return "\n".join(lines) + "\n"


def collect_paths(inputs):
    paths = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            paths += sorted(path.rglob("*.json"))
        else:
            paths.append(path)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Histogram observation sizes in trajectories "
                    "and estimate chars per token from usage.")
    parser.add_argument("paths", nargs="+",
                        help="trajectory JSON files or directories")
    parser.add_argument("--threshold", type=int, default=10000,
                        help="flag observations over this many "
                             "total chars (default 10000)")
    parser.add_argument("--json", action="store_true",
                        help="print results as JSON")
    args = parser.parse_args(argv)
    if args.threshold < 0:
        parser.error("--threshold must not be negative")
    paths = collect_paths(args.paths)
    if not paths:
        print("error: no trajectory files found", file=sys.stderr)
        return 2
    results = []
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            result = analyze(data, threshold=args.threshold)
        except (OSError, ValueError) as error:
            print(f"error: {path}: {error}", file=sys.stderr)
            return 2
        results.append({"path": str(path), **result})
    if args.json:
        print(json.dumps(results, indent=2, sort_keys=True))
    else:
        for result in results:
            sys.stdout.write(format_report(result["path"], result))
        total_obs = sum(len(r["observations"]) for r in results)
        total_over = sum(len(r["over_threshold"]) for r in results)
        print(f"total: {len(results)} trajectories, {total_obs} "
              f"observations, {total_over} over threshold "
              f"{args.threshold}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
