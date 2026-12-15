#!/usr/bin/env python3
"""Sum Claude token usage for session ids, subagents included. Version 2.

Usage: meter_v2.py [--root DIR] [--ratios FILE] [--no-per-call] ID [ID...]

The four token totals, the call count, the file count and the grand total
mean exactly what they meant in meter.py (version 1): usage is read from
the session jsonl file plus every subagent jsonl file under it, streamed
duplicates of one message id count once, and for a duplicated message the
largest value seen for each token type wins. Version 2 adds, under a
meter_version of 2:

- cache_write_split: cache writes broken into 5-minute, 1-hour and unsplit.
  The split comes from usage.cache_creation.ephemeral_5m_input_tokens and
  ephemeral_1h_input_tokens when a log line carries them. Writes with no
  split, and any part of a split that does not add up to the cache write
  total, land in unsplit, so the three buckets always add up to
  cache_creation_input_tokens.
- per_model: the same totals grouped by the model named on each call.
  Calls with no model name group under "unknown".
- per_call: one row per deduped message, with its model. Sorted by
  message id so the output is stable. Use --no-per-call for a compact
  receipt on long sessions.
- biggest_context_tokens: the largest single-call context, counted as
  input plus cache read plus cache write for one deduped message.
  biggest_context names the message and model that hit it, or is null
  when there are no calls. Ties go to the smallest message id.
- cost_units: each token type times a ratio from ratios.json, which sits
  next to this file unless --ratios says otherwise. The ratios are
  recalled published multipliers, marked verified false in that file, with
  a note on where to check them. Cost units are a proxy, not quota: they
  compare token mixes between runs, they are not a bill and they say
  nothing about subscription limits. One ratio set covers every model,
  so cost units do not price one model against another.

Edge cases, on purpose: a malformed line, a line with no message, no
usage or no message id, and non-numeric or negative token counts are
skipped or read as zero, never a crash. A file that cannot be read is
counted in unreadable_files and skipped, so a nonzero value there means
the totals undercount and you should go look. A missing or broken ratios
file is a hard error instead: silently inventing ratios would make the
proxy number look trustworthy when it is not.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from pathlib import Path

KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
SPLIT_5M = "ephemeral_5m_input_tokens"
SPLIT_1H = "ephemeral_1h_input_tokens"
RATIO_KEYS = (
    "input_tokens",
    "cache_creation_5m_input_tokens",
    "cache_creation_1h_input_tokens",
    "cache_creation_unsplit_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
DEFAULT_ROOT = os.path.expanduser("~/.claude/projects")
DEFAULT_RATIOS = Path(__file__).resolve().with_name("ratios.json")
COST_LABEL = "proxy, not quota"
UNKNOWN_MODEL = "unknown"


def token_value(value):
    """Read one token count. Anything that is not a plain non-negative
    number counts as zero, matching version 1 where a missing or null
    count contributed nothing and the running maximum started at zero."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if value > 0 else 0
    if isinstance(value, float) and math.isfinite(value) and value > 0:
        return int(value)
    return 0


def split_from_usage(usage):
    """Return (five_minute, one_hour) cache writes, or None if the line
    carries no split. A cache_creation block with neither key is no split.
    A block with only one key leaves the other lifetime at zero, and the
    caller puts whatever is left over into unsplit."""
    block = usage.get("cache_creation")
    if not isinstance(block, dict):
        return None
    if SPLIT_5M not in block and SPLIT_1H not in block:
        return None
    return token_value(block.get(SPLIT_5M)), token_value(block.get(SPLIT_1H))


def reconcile_split(cache_write_total, split):
    """Turn one call's split into buckets that add up to its cache write
    total. No split means everything is unsplit. A split that adds up to
    less than the total leaves the remainder unsplit, because guessing a
    lifetime for the rest would invent data. A split that adds up to more
    than the total contradicts itself, so it is scaled down in proportion,
    keeping the total honest and the lifetime mix as reported."""
    if split is None:
        return 0, 0, cache_write_total
    five, one = split
    reported = five + one
    if reported <= cache_write_total:
        return five, one, cache_write_total - reported
    if cache_write_total == 0:
        return 0, 0, 0
    exact_five = cache_write_total * five / reported
    exact_one = cache_write_total * one / reported
    scaled_five = math.floor(exact_five)
    scaled_one = math.floor(exact_one)
    leftover = cache_write_total - scaled_five - scaled_one
    # Hand the rounding leftovers to the largest fractional parts first,
    # 5-minute winning a tie, so the result is deterministic.
    order = sorted(
        ((exact_five - scaled_five, 0), (exact_one - scaled_one, 1)),
        key=lambda item: (-item[0], item[1]),
    )
    buckets = [scaled_five, scaled_one]
    for _, index in order[:leftover]:
        buckets[index] += 1
    return buckets[0], buckets[1], 0


def normalize_ratios(raw, origin):
    """Validate a ratios table and return {key: entry} for every ratio
    key. Accepts the ratios.json shape (a top-level "ratios" object whose
    entries carry ratio, source, date and verified) or a flat mapping of
    key to number, which is handy in tests. Extra keys are ignored.
    Anything missing or nonsensical raises ValueError naming the problem,
    because a half-loaded table would quietly corrupt cost units."""
    if not isinstance(raw, dict):
        raise ValueError(f"ratios from {origin} are not a JSON object")
    table = raw.get("ratios", raw)
    if not isinstance(table, dict):
        raise ValueError(f"ratios from {origin}: the ratios entry is not an object")
    entries = {}
    for key in RATIO_KEYS:
        if key not in table:
            raise ValueError(f"ratios from {origin} are missing {key}")
        entry = table[key]
        if isinstance(entry, dict):
            ratio = entry.get("ratio")
            source = entry.get("source", "")
            date = entry.get("date", "")
            verified = bool(entry.get("verified", False))
        else:
            ratio, source, date, verified = entry, "", "", False
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
            raise ValueError(f"ratio {key} from {origin} is not a number: {ratio!r}")
        if not math.isfinite(ratio) or ratio < 0:
            raise ValueError(
                f"ratio {key} from {origin} must be finite and not negative: {ratio!r}"
            )
        entries[key] = {
            "ratio": float(ratio),
            "source": source if isinstance(source, str) else "",
            "date": date if isinstance(date, str) else "",
            "verified": verified,
        }
    return entries


def load_ratios(path=None):
    """Load and validate ratios.json. The default is the file next to this
    script, so the meter works from any working directory. A missing or
    broken file raises, with the path in the message."""
    path = Path(path) if path is not None else DEFAULT_RATIOS
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise OSError(
            f"cannot read ratios file {path}: {error.strerror or error}"
        ) from error
    try:
        raw = json.loads(text)
    except ValueError as error:
        raise ValueError(f"ratios file {path} is not valid JSON: {error}") from error
    return normalize_ratios(raw, str(path))


def session_files(session_id, root):
    """The session log plus every subagent log under it, sorted so repeat
    runs read files in the same order. The id is escaped before it goes
    into a glob pattern, so an id containing pattern characters matches
    only itself."""
    if not isinstance(session_id, str) or not session_id:
        raise ValueError(f"session id must be a non-empty string: {session_id!r}")
    if "/" in session_id or "\\" in session_id:
        raise ValueError(
            f"session id must not contain a path separator: {session_id!r}"
        )
    escaped = glob.escape(session_id)
    files = glob.glob(os.path.join(root, "*", escaped + ".jsonl"))
    files += glob.glob(
        os.path.join(root, "*", escaped, "subagents", "**", "*.jsonl"),
        recursive=True,
    )
    return sorted(files)


def read_calls(files):
    """Read every file and return (calls, unreadable_count). Calls maps an
    internal key to one record per message id, with the version 1 maximum
    per token type. The model is the first non-empty model name seen for
    that message. The cache split is taken from the duplicate line with
    the largest cache write count, preferring a line that carries a split
    when counts tie, because the largest line is the finished stream and
    a split from an earlier partial line would not describe it."""
    calls = {}
    unreadable = 0
    for path in files:
        try:
            handle = open(path, encoding="utf-8", errors="ignore")
        except OSError:
            unreadable += 1
            continue
        with handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    message = json.loads(line)["message"]
                    usage = message["usage"]
                    message_id = message["id"]
                except (ValueError, KeyError, TypeError):
                    continue
                if not isinstance(usage, dict):
                    continue
                if isinstance(message_id, (str, int)) or message_id is None:
                    key = message_id
                else:
                    # Version 1 would crash on an unhashable id. Key it by
                    # its JSON text instead of losing the whole run.
                    key = json.dumps(message_id, sort_keys=True)
                record = calls.get(key)
                if record is None:
                    record = {
                        "message_id": message_id,
                        "model": None,
                        "tokens": dict.fromkeys(KEYS, 0),
                        "split": None,
                        "split_rank": (-1, -1),
                    }
                    calls[key] = record
                for name in KEYS:
                    value = token_value(usage.get(name))
                    if value > record["tokens"][name]:
                        record["tokens"][name] = value
                model = message.get("model")
                if record["model"] is None and isinstance(model, str) and model.strip():
                    record["model"] = model
                split = split_from_usage(usage)
                rank = (
                    token_value(usage.get("cache_creation_input_tokens")),
                    sum(split) if split is not None else -1,
                )
                if rank > record["split_rank"]:
                    record["split_rank"] = rank
                    record["split"] = split
    return calls, unreadable


def call_row(record):
    """Build the output row for one deduped call."""
    tokens = record["tokens"]
    five, one, unsplit = reconcile_split(
        tokens["cache_creation_input_tokens"], record["split"]
    )
    context = (
        tokens["input_tokens"]
        + tokens["cache_read_input_tokens"]
        + tokens["cache_creation_input_tokens"]
    )
    row = {
        "message_id": record["message_id"],
        "model": record["model"] or UNKNOWN_MODEL,
    }
    row.update(tokens)
    row["total"] = sum(tokens.values())
    row["context_tokens"] = context
    row["cache_write_split"] = {
        SPLIT_5M: five,
        SPLIT_1H: one,
        "unsplit_input_tokens": unsplit,
    }
    return row


def cost_units(token_counts, ratios):
    """Price a set of token counts with the ratio table. Returns the
    rounded total and a per-type breakdown that echoes each ratio with
    its source, date and verified flag, so a receipt shows exactly which
    unverified numbers produced it."""
    detail = {}
    total = 0.0
    for key in RATIO_KEYS:
        entry = ratios[key]
        units = token_counts[key] * entry["ratio"]
        total += units
        detail[key] = {
            "tokens": token_counts[key],
            "ratio": entry["ratio"],
            "units": round(units, 4),
            "source": entry["source"],
            "date": entry["date"],
            "verified": entry["verified"],
        }
    return round(total, 4), detail


def ratio_token_counts(totals, split):
    """Map the four totals plus the cache split onto ratio keys."""
    return {
        "input_tokens": totals["input_tokens"],
        "cache_creation_5m_input_tokens": split[SPLIT_5M],
        "cache_creation_1h_input_tokens": split[SPLIT_1H],
        "cache_creation_unsplit_input_tokens": split["unsplit_input_tokens"],
        "cache_read_input_tokens": totals["cache_read_input_tokens"],
        "output_tokens": totals["output_tokens"],
    }


def meter(session_id, root=DEFAULT_ROOT, ratios=None, ratios_path=None,
          include_per_call=True):
    """Meter one session. ratios may be a table in ratios.json shape or a
    flat key-to-number mapping; when it is None the table is loaded from
    ratios_path, or from ratios.json next to this file."""
    if ratios is not None:
        ratio_table = normalize_ratios(ratios, "the ratios argument")
    else:
        ratio_table = load_ratios(ratios_path)
    files = session_files(session_id, root)
    calls, unreadable = read_calls(files)
    rows = [call_row(record) for record in calls.values()]
    rows.sort(key=lambda row: (row["message_id"] is not None, str(row["message_id"])))

    totals = {name: sum(row[name] for row in rows) for name in KEYS}
    split = {
        name: sum(row["cache_write_split"][name] for row in rows)
        for name in (SPLIT_5M, SPLIT_1H, "unsplit_input_tokens")
    }

    per_model = {}
    for row in rows:
        bucket = per_model.setdefault(
            row["model"],
            {
                "calls": 0,
                **dict.fromkeys(KEYS, 0),
                "total": 0,
                "biggest_context_tokens": 0,
                "cache_write_split": {
                    SPLIT_5M: 0,
                    SPLIT_1H: 0,
                    "unsplit_input_tokens": 0,
                },
            },
        )
        bucket["calls"] += 1
        for name in KEYS:
            bucket[name] += row[name]
        bucket["total"] += row["total"]
        if row["context_tokens"] > bucket["biggest_context_tokens"]:
            bucket["biggest_context_tokens"] = row["context_tokens"]
        for name in bucket["cache_write_split"]:
            bucket["cache_write_split"][name] += row["cache_write_split"][name]
    for bucket in per_model.values():
        units, _ = cost_units(ratio_token_counts(bucket, bucket["cache_write_split"]),
                              ratio_table)
        bucket["cost_units"] = units
    per_model = {name: per_model[name] for name in sorted(per_model)}

    biggest = None
    for row in rows:
        if biggest is None or row["context_tokens"] > biggest["context_tokens"]:
            biggest = row
    units, detail = cost_units(ratio_token_counts(totals, split), ratio_table)

    result = {
        "meter_version": 2,
        **totals,
        "calls": len(rows),
        "files": len(files),
        "total": sum(totals.values()),
        "cache_write_split": split,
        "per_model": per_model,
    }
    if include_per_call:
        result["per_call"] = rows
    result["biggest_context_tokens"] = biggest["context_tokens"] if biggest else 0
    result["biggest_context"] = (
        {
            "context_tokens": biggest["context_tokens"],
            "message_id": biggest["message_id"],
            "model": biggest["model"],
        }
        if biggest
        else None
    )
    result["cost_units"] = units
    result["cost_units_label"] = COST_LABEL
    result["cost_units_detail"] = detail
    result["ratios_all_verified"] = all(
        entry["verified"] for entry in ratio_table.values()
    )
    result["unreadable_files"] = unreadable
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Sum Claude token usage per session id, subagents included. "
                    "Cost units are a proxy, not quota."
    )
    parser.add_argument("--root", default=DEFAULT_ROOT,
                        help="projects directory holding session logs "
                             "(default: ~/.claude/projects)")
    parser.add_argument("--ratios", default=None,
                        help="ratios JSON file (default: ratios.json next to "
                             "this script)")
    parser.add_argument("--no-per-call", action="store_true",
                        help="omit the per-call rows for a compact receipt")
    parser.add_argument("session_ids", nargs="*", metavar="ID",
                        help="session ids to meter, one JSON line each")
    args = parser.parse_args(argv)
    if not args.session_ids:
        return 0
    try:
        ratio_table = load_ratios(args.ratios)
        for session_id in args.session_ids:
            result = meter(
                session_id,
                root=args.root,
                ratios={"ratios": ratio_table},
                include_per_call=not args.no_per_call,
            )
            print(json.dumps({"session": session_id, **result}))
    except (OSError, ValueError) as error:
        print(f"meter_v2: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
