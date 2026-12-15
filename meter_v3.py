#!/usr/bin/env python3
"""Sum Claude token usage for session ids, subagents included. Version 3.1.

Usage: meter_v3.py [--root DIR] [--ratios FILE] [--no-per-call] ID [ID...]

Version 3.1 note: this is version 3 with one matcher fix, and it still
reports meter_version 3. The real ratios_checked.json lists Haiku 5.5
twice, as "Claude Haiku 5.5 (prompts up to 100,000 tokens)" and
"Claude Haiku 5.5 (prompts over 100,000 tokens)", because the dollar
prices differ by prompt length. The ratio multipliers don't differ,
and a log id like claude-haiku-5-5 doesn't say which tier a call fell
in, so the matcher now keeps both tier names instead of letting the
second entry silently overwrite the first. Each per_model bucket
gains ratios_matched_models, the full list of table names the model
matched; ratios_matched_model stays a single string, the first name
in that sorted list, so existing readers don't break. It is a stable
representative, not a claim about prompt length. Two entries that
normalize to the same model but carry different ratios still raise,
because then picking either one would be a guess. The built-in table
now carries the same two Haiku 5.5 tier names as the checked file, so
the answer doesn't change when ratios_checked.json isn't beside this
script. Tests, both ways: python3 -m unittest test_meter_v3 -v

Token counting is unchanged from versions 1 and 2: usage is read from
the session jsonl file plus every subagent jsonl file under it, streamed
duplicates of one message id count once, and for a duplicated message the
largest value seen for each token type wins. Version 3 changes only the
cost-unit step, and reports meter_version 3. The version 2 fields keep
their meanings, with these additions and one change:

- Per-model cost ratios. The ratios table may carry a "models" section
  (the ratios_checked.json shape checked 2026-12-14): cache reads cost
  0.05x input for Sonnet 5.5 and Opus 5.5, 0.025x for Fable and Mythos
  5.1 and 5.2, and 0.1x for most other listed models. Output is 5x
  input, cache writes are 1.25x (5 minute) and 2x (1 hour), and unsplit
  cache writes stay at the 1.25x assumption, verified false. Each
  per_model bucket is priced with its own model ratios and gains
  cost_units_detail, ratios_matched_model, ratios_matched_models
  (every table name it matched, both Haiku 5.5 tiers included) and
  ratios_fallback.
- Unknown model fallback. A model with no entry in the models section
  (including calls with no model name) is priced with the default ratio
  set and flagged: ratios_fallback true in its per_model bucket, and
  the model name listed in the top-level ratios_fallback_models.
  Model names are matched loosely, so a log id like
  claude-sonnet-5-5 or claude-sonnet-4-5-20250929 matches the table
  entry "Claude Sonnet 5.5" or "Claude Sonnet 4.5".
- cost_units is the sum of the per-model cost units.
  cost_units_detail aggregates tokens and units per token type across
  models. Its ratio is the shared ratio when every model used the
  same one, else the effective units-per-token ratio, with
  ratio_varies_by_model true.
- Ratios source. With no --ratios, ratios_checked.json next to this
  script wins, then ratios.json next to this script, then a built-in
  copy of the table checked 2026-12-14, so the meter works when only
  this file is copied. An explicit --ratios file that is missing or
  broken is still a hard error: silently inventing ratios would make
  the proxy number look trustworthy when it is not.

Cost units are a proxy, not quota: they compare token mixes between
runs, they are not a bill and they say nothing about subscription
limits. Ratios are relative to each model own base input price, so
cost units do not price one model against another in dollars.

Edge cases, on purpose: a malformed line, a line with no message, no
usage or no message id, and non-numeric or negative token counts are
skipped or read as zero, never a crash. A file that cannot be read is
counted in unreadable_files and skipped, so a nonzero value there means
the totals undercount and you should go look.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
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
DEFAULT_RATIOS_CHECKED = Path(__file__).resolve().with_name("ratios_checked.json")
DEFAULT_RATIOS = Path(__file__).resolve().with_name("ratios.json")
CHECKED_SOURCE = (
    "https://platform.claude.com/docs/en/about-claude/pricing and "
    "https://platform.claude.com/docs/en/build-with-claude/prompt-caching"
)
CHECKED_DATE = "2026-12-14"
# Built-in copy of the per-model cache-read multipliers from
# ratios_checked.json, checked 2026-12-14. Output (5x), 5-minute writes
# (1.25x) and 1-hour writes (2x) were the same for every listed model.
# A ratios file next to this script, or --ratios, overrides this table.
BUILTIN_CACHE_READ = {
    "Claude Fable 5": 0.1,
    "Claude Fable 5.1": 0.025,
    "Claude Fable 5.2": 0.025,
    "Claude Haiku 4.5": 0.1,
    # Haiku 5.5 has two prompt-length price tiers in the checked
    # file, with identical multipliers. Both names stay, as in the
    # file, so the built-in table matches it name for name.
    "Claude Haiku 5.5 (prompts over 100,000 tokens)": 0.1,
    "Claude Haiku 5.5 (prompts up to 100,000 tokens)": 0.1,
    "Claude Mythos 5": 0.1,
    "Claude Mythos 5.1": 0.025,
    "Claude Mythos 5.2": 0.025,
    "Claude Opus 4": 0.1,
    "Claude Opus 4.1": 0.1,
    "Claude Opus 4.5": 0.1,
    "Claude Opus 4.6": 0.1,
    "Claude Opus 4.7": 0.1,
    "Claude Opus 4.8": 0.1,
    "Claude Opus 5": 0.1,
    "Claude Opus 5.5": 0.05,
    "Claude Sonnet 4": 0.1,
    "Claude Sonnet 4.5": 0.1,
    "Claude Sonnet 4.6": 0.1,
    "Claude Sonnet 5": 0.1,
    "Claude Sonnet 5.5": 0.05,
}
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


def _ratio_entry(ratio, source, date, verified, key, origin):
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
        raise ValueError(f"ratio {key} from {origin} is not a number: {ratio!r}")
    if not math.isfinite(ratio) or ratio < 0:
        raise ValueError(
            f"ratio {key} from {origin} must be finite and not negative: {ratio!r}"
        )
    return {
        "ratio": float(ratio),
        "source": source if isinstance(source, str) else "",
        "date": date if isinstance(date, str) else "",
        "verified": bool(verified),
    }


def _entries_from_table(table, origin):
    entries = {}
    for key in RATIO_KEYS:
        if key not in table:
            raise ValueError(f"ratios from {origin} are missing {key}")
        entry = table[key]
        if isinstance(entry, dict):
            entries[key] = _ratio_entry(
                entry.get("ratio"), entry.get("source", ""),
                entry.get("date", ""), entry.get("verified", False),
                key, origin,
            )
        else:
            entries[key] = _ratio_entry(entry, "", "", False, key, origin)
    return entries


def normalize_model_name(name):
    """Loose key for matching a log model id to a ratios table name.

    "Claude Sonnet 5.5", "claude-sonnet-5-5" and
    "claude-sonnet-4-5-20250929" style ids all reduce to family plus
    version, for example "sonnet 5.5". A trailing date or "latest"
    token and any parenthetical tier note are dropped, so both
    Haiku 5.5 prompt-length tiers reduce to "haiku 5.5".
    normalize_ratios keeps both tier names on the merged entry, so
    dropping the note here loses nothing for cost units or for the
    report.
    """
    if not isinstance(name, str):
        return ""
    text = name.lower()
    text = text.split("(", 1)[0]
    tokens = [t for t in re.split(r"[^a-z0-9.]+", text) if t]
    tokens = [t for t in tokens if t != "latest"]
    if tokens and tokens[0] == "claude":
        tokens = tokens[1:]
    # Drop a trailing date stamp such as 20250929.
    while tokens and tokens[-1].isdigit() and len(tokens[-1]) >= 6:
        tokens.pop()
    # Join a split version: sonnet 5 5 means sonnet 5.5. Only the last
    # two tokens can be a version, and only when both are short numbers.
    if (len(tokens) >= 3 and tokens[-1].isdigit() and tokens[-2].isdigit()
            and len(tokens[-1]) <= 2 and len(tokens[-2]) <= 2):
        tokens = tokens[:-2] + [tokens[-2] + "." + tokens[-1]]
    return " ".join(tokens)


def _model_entries(name, entry, default_entries, origin):
    """Build one model ratio set from a ratios_checked.json models
    entry. Unsplit writes have no per-model figure, so they keep the
    default entry, assumption flag and all."""
    if not isinstance(entry, dict):
        raise ValueError(f"model ratios for {name!r} from {origin} are not an object")
    fields = {
        "cache_creation_5m_input_tokens": "cache_creation_5m_multiplier",
        "cache_creation_1h_input_tokens": "cache_creation_1h_multiplier",
        "cache_read_input_tokens": "cache_read_multiplier",
        "output_tokens": "output_ratio",
    }
    entries = {
        "input_tokens": _ratio_entry(
            1.0, entry.get("source", ""), entry.get("date", ""),
            entry.get("verified", False), "input_tokens", origin),
        "cache_creation_unsplit_input_tokens":
            default_entries["cache_creation_unsplit_input_tokens"],
    }
    for key, field in fields.items():
        if field not in entry:
            raise ValueError(
                f"model ratios for {name!r} from {origin} are missing {field}")
        entries[key] = _ratio_entry(
            entry[field], entry.get("source", ""), entry.get("date", ""),
            entry.get("verified", False), f"{name} {field}", origin)
    return entries


def normalize_ratios(raw, origin):
    """Validate a ratios table. Returns {"default": entries, "models":
    {normalized name: {"name": first display name, "names": every
    display name that normalized to this model, sorted, "ratios":
    entries}}}. Tier entries for one model, like the two Haiku 5.5
    prompt-length tiers, share a normalized name; when their ratios
    agree they merge and every tier name is kept, and when they don't
    agree this raises instead of guessing which tier a log id meant.

    Accepts the ratios_checked.json shape (top-level "ratios" plus a
    "models" section), the version 2 ratios.json shape (just "ratios"),
    or a flat mapping of key to number, which is handy in tests. Extra
    keys are ignored. Anything missing or nonsensical raises
    ValueError naming the problem, because a half-loaded table would
    quietly corrupt cost units. An already normalized table passes
    through unchanged."""
    if isinstance(raw, dict) and "default" in raw and "models" in raw:
        return raw
    if not isinstance(raw, dict):
        raise ValueError(f"ratios from {origin} are not a JSON object")
    table = raw.get("ratios", raw)
    if not isinstance(table, dict):
        raise ValueError(f"ratios from {origin}: the ratios entry is not an object")
    default_entries = _entries_from_table(table, origin)
    models = {}
    raw_models = raw.get("models", {})
    if not isinstance(raw_models, dict):
        raise ValueError(f"ratios from {origin}: the models entry is not an object")
    for name, entry in raw_models.items():
        key = normalize_model_name(name)
        if not key:
            raise ValueError(f"ratios from {origin}: bad model name {name!r}")
        entries = _model_entries(name, entry, default_entries, origin)
        if key in models:
            if models[key]["ratios"] != entries:
                raise ValueError(
                    f"ratios from {origin}: model {name!r} collides with "
                    f"{models[key]['name']!r} but has different ratios")
            # Same model, same ratios, another name: a price tier.
            # Keep every tier name, sorted, so the reported match
            # doesn't depend on the order entries appear in the file.
            if name not in models[key]["names"]:
                models[key]["names"].append(name)
                models[key]["names"].sort()
                models[key]["name"] = models[key]["names"][0]
        else:
            models[key] = {"name": name, "names": [name], "ratios": entries}
    return {"default": default_entries, "models": models}


def builtin_ratios():
    """The built-in checked table, in ratios_checked.json shape."""
    def entry(ratio, verified=True, source=CHECKED_SOURCE):
        return {"ratio": ratio, "source": source, "date": CHECKED_DATE,
                "verified": verified}
    return {
        "label": COST_LABEL,
        "ratios": {
            "input_tokens": entry(1.0),
            "cache_creation_5m_input_tokens": entry(1.25),
            "cache_creation_1h_input_tokens": entry(2.0),
            "cache_creation_unsplit_input_tokens": entry(
                1.25, verified=False,
                source="Assumption, not a published figure: unsplit "
                       "cache writes are charged at the 5-minute rate."),
            "cache_read_input_tokens": entry(0.1),
            "output_tokens": entry(5.0),
        },
        "models": {
            name: {
                "cache_read_multiplier": cache_read,
                "cache_creation_5m_multiplier": 1.25,
                "cache_creation_1h_multiplier": 2.0,
                "output_ratio": 5.0,
                "source": CHECKED_SOURCE,
                "date": CHECKED_DATE,
                "verified": True,
            }
            for name, cache_read in BUILTIN_CACHE_READ.items()
        },
    }


def load_ratios(path=None):
    """Load and validate a ratios file. With no path, ratios_checked.json
    next to this script wins, then ratios.json next to this script,
    then the built-in checked table. An explicit path that cannot be
    read or parsed raises, with the path in the message."""
    if path is None:
        for candidate in (DEFAULT_RATIOS_CHECKED, DEFAULT_RATIOS):
            if candidate.is_file():
                path = candidate
                break
        else:
            return normalize_ratios(builtin_ratios(), "the built-in table")
    path = Path(path)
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


def ratios_match(model, ratio_table):
    """Return (entries, matched display names) for one model. The
    list is empty when nothing matched, one name for an ordinary
    match, and every tier name when the table lists price tiers for
    the model, as it does for Haiku 5.5. The caller prices a
    no-match with the default set and flags the fallback."""
    hit = ratio_table["models"].get(normalize_model_name(model))
    if hit is None:
        return ratio_table["default"], []
    # Tables normalized before v3.1 have no "names" list; the single
    # display name is the whole list for those.
    return hit["ratios"], list(hit.get("names") or [hit["name"]])


def ratios_for_model(model, ratio_table):
    """Return (entries, matched display name or None) for one model.
    Kept for callers from version 3; ratios_match is the fuller form.
    When tier entries matched, the name is the first tier in sorted
    order, a stable representative rather than a prompt-length claim,
    since the log id doesn't say which tier a call fell in."""
    entries, names = ratios_match(model, ratio_table)
    return entries, names[0] if names else None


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
    """Meter one session. ratios may be a table in ratios_checked.json
    shape, the older ratios.json shape, or a flat key-to-number
    mapping; when it is None the table is loaded from ratios_path, or
    from the default source described in load_ratios."""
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
    fallback_models = []
    for name, bucket in per_model.items():
        entries, matched_names = ratios_match(name, ratio_table)
        units, detail = cost_units(
            ratio_token_counts(bucket, bucket["cache_write_split"]), entries)
        bucket["cost_units"] = units
        bucket["cost_units_detail"] = detail
        bucket["ratios_matched_model"] = (
            matched_names[0] if matched_names else None)
        bucket["ratios_matched_models"] = matched_names
        bucket["ratios_fallback"] = not matched_names
        if not matched_names:
            fallback_models.append(name)
    per_model = {name: per_model[name] for name in sorted(per_model)}
    fallback_models.sort()

    biggest = None
    for row in rows:
        if biggest is None or row["context_tokens"] > biggest["context_tokens"]:
            biggest = row
    # Aggregate detail across models. Tokens and units add up; the
    # ratio is the shared ratio, or the effective units per token
    # when models priced a token type differently (cache reads).
    units = round(sum(b["cost_units"] for b in per_model.values()), 4)
    counts = ratio_token_counts(totals, split)
    detail = {}
    for key in RATIO_KEYS:
        parts = [b["cost_units_detail"][key] for b in per_model.values()]
        ratios_used = {part["ratio"] for part in parts}
        part_units = round(sum(part["units"] for part in parts), 4)
        default_entry = ratio_table["default"][key]
        if len(ratios_used) <= 1:
            ratio = ratios_used.pop() if ratios_used else default_entry["ratio"]
            varies = False
        else:
            ratio = round(part_units / counts[key], 6) if counts[key] else 0.0
            varies = True
        detail[key] = {
            "tokens": counts[key],
            "ratio": ratio,
            "ratio_varies_by_model": varies,
            "units": part_units,
            "source": default_entry["source"],
            "date": default_entry["date"],
            "verified": default_entry["verified"],
        }

    result = {
        "meter_version": 3,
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
    result["ratios_fallback_models"] = fallback_models
    result["ratios_all_verified"] = all(
        entry["verified"]
        for entries in [ratio_table["default"]]
        + [hit["ratios"] for hit in ratio_table["models"].values()]
        for entry in entries.values()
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
                        help="ratios JSON file (default: ratios_checked.json "
                             "next to this script, else the built-in "
                             "checked table)")
    parser.add_argument("--no-per-call", action="store_true",
                        help="omit the per-call rows for a compact receipt")
    parser.add_argument("session_ids", nargs="*", metavar="ID",
                        help="session ids to meter, one JSON line each")
    args = parser.parse_args(argv)
    if not args.session_ids:
        return 0
    try:
        # Load once up front so a broken ratios file fails before any
        # session line is printed, then hand the table to meter.
        ratio_table = load_ratios(args.ratios)
        for session_id in args.session_ids:
            result = meter(
                session_id,
                root=args.root,
                ratios=ratio_table,
                include_per_call=not args.no_per_call,
            )
            print(json.dumps({"session": session_id, **result}))
    except (OSError, ValueError) as error:
        print(f"meter_v3: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
