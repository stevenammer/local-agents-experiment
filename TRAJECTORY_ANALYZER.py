#!/usr/bin/env python3
"""Analyze a mini-swe-agent trajectory file, offline, stdlib only.

It reads a ``*.traj.json`` file in the ``mini-swe-agent-1.1`` format
(``info.model_stats`` plus ``messages[].extra.cost`` /
``messages[].extra.timestamp`` / ``messages[].extra.response``) and
prints per-message sizes, the largest observations, the cumulative
character count, and whether the agent ran ``git commit``.

Honesty labels, because I haven't opened a real trajectory for this job:

- The field names above come from the job spec and from
  ``MINI_METER_HOWTO.md`` (queue 2), not from a real file I've inspected.
  Anything beyond those names is UNVERIFIED here.
- "Observation" is a heuristic classification, not a field in the file.
  A non-system, non-assistant message counts as an observation when its
  content looks like the JSON observation body (``returncode`` plus
  ``output`` / ``output_head``), when it carries the ``[meter]`` line, or
  when it's a user/tool message after the first user message (the first
  user message is treated as the task prompt). If your run's message
  shapes differ, the largest-observations list can misclassify, so check
  it against the per-message table, which doesn't depend on the heuristic.
- Sizes are character counts of message content. They aren't token
  counts, and this script doesn't convert between the two.
- ``git commit`` detection distinguishes a match inside an action command
  (``messages[].extra.actions``) from a match in assistant prose only.
  The action shape itself is UNVERIFIED here, so the script also scans
  the serialized ``extra.actions`` value and the assistant content. A
  prose-only match doesn't prove the command ran.
- Token usage field names inside ``extra.response`` are UNVERIFIED (the
  howto says the same), so the script doesn't assume any. If a response
  carries a ``usage`` dict, it sums the numeric values by whatever key
  names are actually present and prints them as-is.

Usage:
    python3 TRAJECTORY_ANALYZER.py path/to/run.traj.json [--top N] [--json]
"""

import argparse
import json
import re
import sys

EXPECTED_FORMAT = "mini-swe-agent-1.1"
GIT_COMMIT_RE = re.compile(r"\bgit\s+commit\b")
OBSERVATION_ROLES = ("user", "tool", "observation", "function")


def message_text(message):
    """Return the message content as text, whatever shape it's in.

    Strings pass through. Lists of parts contribute their ``text`` or
    ``content`` string fields. Anything else is JSON-serialized so its
    size is still counted instead of silently dropped.
    """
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
                    value = part.get(key)
                    if isinstance(value, str):
                        parts.append(value)
                        break
                else:
                    parts.append(json.dumps(part, sort_keys=True))
            else:
                parts.append(json.dumps(part, sort_keys=True))
        return "".join(parts)
    if content is None:
        return ""
    return json.dumps(content, sort_keys=True)


def looks_like_observation_body(text):
    """True when the text looks like the JSON observation template body."""
    stripped = text.strip()
    if "[meter]" in text:
        return True
    if not stripped.startswith("{"):
        return False
    # The meter line, when present, sits after the JSON body, so a strict
    # json.loads of the whole text can fail. Fall back to key sniffing.
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return '"returncode"' in stripped and (
            '"output"' in stripped or '"output_head"' in stripped
        )
    if not isinstance(parsed, dict):
        return False
    return "returncode" in parsed and (
        "output" in parsed or "output_head" in parsed
    )


def classify(message, index, first_user_index):
    """Classify one message. Returns (kind, basis) where basis says why."""
    role = message.get("role", "")
    if role == "system":
        return "system", "role"
    if role == "assistant":
        return "assistant", "role"
    text = message_text(message)
    if looks_like_observation_body(text):
        return "observation", "observation-shaped content (heuristic)"
    if role in OBSERVATION_ROLES:
        if index == first_user_index:
            return "task", "first user message (heuristic)"
        return "observation", "user/tool role after the task (heuristic)"
    return "other", "unrecognized role %r" % (role,)


def action_commands(message):
    """Best-effort list of command strings from extra.actions.

    The exact action shape is UNVERIFIED here, so this accepts dicts with
    a ``command`` string, plain strings, and anything else serialized.
    """
    extra = message.get("extra") or {}
    actions = extra.get("actions")
    if not isinstance(actions, list):
        return []
    commands = []
    for action in actions:
        if isinstance(action, dict) and isinstance(action.get("command"), str):
            commands.append(action["command"])
        elif isinstance(action, str):
            commands.append(action)
        else:
            commands.append(json.dumps(action, sort_keys=True))
    return commands


def usage_totals(messages):
    """Sum numeric values in extra.response.usage by their actual keys.

    No field name is assumed. Non-numeric values are ignored, and a
    response without a usage dict contributes nothing.
    """
    totals = {}
    responses_seen = 0
    usage_seen = 0
    for message in messages:
        extra = message.get("extra") or {}
        response = extra.get("response")
        if response is None:
            continue
        responses_seen += 1
        if isinstance(response, dict) and isinstance(response.get("usage"), dict):
            usage_seen += 1
            for key, value in response["usage"].items():
                if isinstance(value, bool):
                    continue
                if isinstance(value, (int, float)):
                    totals[key] = totals.get(key, 0) + value
    return {
        "responses_seen": responses_seen,
        "usage_dicts_seen": usage_seen,
        "totals_by_key_as_found": totals,
    }


def analyze(data, top=5):
    """Analyze a parsed trajectory dict. Pure function, no I/O."""
    if not isinstance(data, dict):
        raise ValueError("trajectory top level isn't a JSON object")
    info = data.get("info") or {}
    messages = data.get("messages")
    if not isinstance(messages, list):
        raise ValueError("trajectory doesn't have a messages list")

    warnings = []
    fmt = data.get("trajectory_format")
    if fmt != EXPECTED_FORMAT:
        warnings.append(
            "trajectory_format is %r, not %r; field meanings are UNVERIFIED "
            "for this file" % (fmt, EXPECTED_FORMAT)
        )
    model_stats = info.get("model_stats") or {}
    if not model_stats:
        warnings.append("info.model_stats is missing or empty")

    first_user_index = None
    for i, message in enumerate(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            first_user_index = i
            break

    rows = []
    cumulative = 0
    extra_cost_total = 0.0
    extra_cost_seen = 0
    git_in_action = []
    git_in_prose_only = []

    for i, message in enumerate(messages):
        if not isinstance(message, dict):
            warnings.append("messages[%d] isn't an object; counted as empty" % i)
            message = {}
        text = message_text(message)
        size = len(text)
        cumulative += size
        kind, basis = classify(message, i, first_user_index)
        extra = message.get("extra") or {}
        cost = extra.get("cost")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            extra_cost_total += cost
            extra_cost_seen += 1
        else:
            cost = None
        timestamp = extra.get("timestamp")
        if not isinstance(timestamp, (int, float, str)):
            timestamp = None

        if message.get("role") == "assistant":
            commands = action_commands(message)
            action_hit = any(GIT_COMMIT_RE.search(c) for c in commands)
            prose_hit = bool(GIT_COMMIT_RE.search(text))
            if action_hit:
                git_in_action.append(i)
            elif prose_hit:
                git_in_prose_only.append(i)

        preview = " ".join(text.split())[:80]
        rows.append(
            {
                "index": i,
                "role": message.get("role", ""),
                "kind": kind,
                "kind_basis": basis,
                "chars": size,
                "cumulative_chars": cumulative,
                "cost": cost,
                "timestamp": timestamp,
                "preview": preview,
            }
        )

    observations = [r for r in rows if r["kind"] == "observation"]
    largest = sorted(observations, key=lambda r: r["chars"], reverse=True)[:top]

    if git_in_action:
        git_verdict = "yes, in an action command"
    elif git_in_prose_only:
        git_verdict = (
            "UNVERIFIED, matched assistant text only, "
            "doesn't prove it ran"
        )
    else:
        git_verdict = "no match in assistant actions or text"

    return {
        "trajectory_format": fmt,
        "mini_version": info.get("mini_version"),
        "exit_status": info.get("exit_status"),
        "model_stats": {
            "api_calls": model_stats.get("api_calls"),
            "instance_cost": model_stats.get("instance_cost"),
        },
        "message_count": len(rows),
        "assistant_message_count": sum(
            1 for r in rows if r["kind"] == "assistant"
        ),
        "observation_count": len(observations),
        "total_chars": cumulative,
        "extra_cost_total": extra_cost_total if extra_cost_seen else None,
        "extra_cost_messages": extra_cost_seen,
        "usage": usage_totals(messages),
        "git_commit": {
            "verdict": git_verdict,
            "action_message_indexes": git_in_action,
            "prose_only_message_indexes": git_in_prose_only,
        },
        "rows": rows,
        "largest_observations": largest,
        "warnings": warnings,
    }


def format_report(result):
    lines = []
    lines.append("Trajectory format: %r" % (result["trajectory_format"],))
    lines.append("mini_version: %r" % (result["mini_version"],))
    lines.append("exit_status: %r" % (result["exit_status"],))
    stats = result["model_stats"]
    lines.append(
        "info.model_stats: api_calls=%r instance_cost=%r"
        % (stats["api_calls"], stats["instance_cost"])
    )
    lines.append(
        "Messages: %d (assistant %d, observations %d by heuristic)"
        % (
            result["message_count"],
            result["assistant_message_count"],
            result["observation_count"],
        )
    )
    for warning in result["warnings"]:
        lines.append("WARNING: " + warning)
    lines.append("")
    lines.append("Per-message sizes (content chars, not tokens):")
    lines.append(
        "%-6s %-10s %-12s %10s %12s %10s  %s"
        % ("index", "role", "kind", "chars", "cumulative", "cost", "preview")
    )
    for row in result["rows"]:
        cost = "-" if row["cost"] is None else "%.4f" % row["cost"]
        lines.append(
            "%-6d %-10s %-12s %10d %12d %10s  %s"
            % (
                row["index"],
                row["role"],
                row["kind"],
                row["chars"],
                row["cumulative_chars"],
                cost,
                row["preview"],
            )
        )
        if row["timestamp"] is not None:
            lines.append("       timestamp: %r" % (row["timestamp"],))
    lines.append("")
    lines.append(
        "Cumulative character count (all message content): %d chars"
        % result["total_chars"]
    )
    if result["extra_cost_total"] is not None:
        lines.append(
            "Sum of messages[].extra.cost over %d messages: %.4f"
            % (result["extra_cost_messages"], result["extra_cost_total"])
        )
    else:
        lines.append("No numeric messages[].extra.cost values found.")
    usage = result["usage"]
    lines.append(
        "extra.response present on %d messages, usage dict on %d; "
        "usage totals by key as found (field names UNVERIFIED): %r"
        % (
            usage["responses_seen"],
            usage["usage_dicts_seen"],
            usage["totals_by_key_as_found"],
        )
    )
    lines.append("")
    lines.append("Largest observations (heuristic classification):")
    if result["largest_observations"]:
        for row in result["largest_observations"]:
            lines.append(
                "  index %d: %d chars, cumulative %d at that point, basis: %s"
                % (
                    row["index"],
                    row["chars"],
                    row["cumulative_chars"],
                    row["kind_basis"],
                )
            )
            lines.append("    preview: %s" % row["preview"])
    else:
        lines.append("  none classified as observations")
    lines.append("")
    git = result["git_commit"]
    lines.append("Ran git commit: %s" % git["verdict"])
    lines.append(
        "  action matches at message indexes: %r"
        % (git["action_message_indexes"],)
    )
    lines.append(
        "  prose-only matches at message indexes: %r"
        % (git["prose_only_message_indexes"],)
    )
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Analyze a mini-swe-agent *.traj.json file offline."
    )
    parser.add_argument("path", help="path to the trajectory JSON file")
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="how many largest observations to list (default 5)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the analysis as JSON instead of text",
    )
    args = parser.parse_args(argv)
    if args.top < 0:
        parser.error("--top can't be negative")

    try:
        with open(args.path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        print("can't read %s: %s" % (args.path, exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print("%s isn't valid JSON: %s" % (args.path, exc), file=sys.stderr)
        return 2

    try:
        result = analyze(data, top=args.top)
    except ValueError as exc:
        print("can't analyze %s: %s" % (args.path, exc), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
