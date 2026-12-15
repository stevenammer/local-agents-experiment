#!/usr/bin/env python3
"""Append-only JSONL ledger for agent run results. No network.

Usage:
    python3 ledger.py --file runs.jsonl add --batch b1 --arm F0 \
        --config-sha256 <64 hex chars> --task-id toy-1 \
        --vault pass --exit-class CLEAN_SUBMIT --minutes 12.5
    python3 ledger.py --file runs.jsonl list [--arm F0] [--json]
    python3 ledger.py --file runs.jsonl summarize-by-arm [--json]

Each line is one JSON object; see LEDGER_SCHEMA.md for the fields.
The file is only ever appended to. Existing lines aren't rewritten,
reordered, or deleted by this tool, and duplicates aren't merged:
if you add the same run twice, it counts twice, because the tool
can't tell a duplicate from a genuine repeat run.

Malformed existing lines (bad JSON, missing fields, values that
don't validate, blank lines) are reported on stderr with their
line numbers and skipped for list and summarize-by-arm. They don't
stop the valid records from printing, but the exit code is 2 so a
script can't mistake a partly broken ledger for a clean one. The
add command still appends when old lines are malformed (appending
doesn't make them worse), warns about them, and also exits 2. If
the file doesn't end in a newline, add writes a newline first so
the new record doesn't get glued onto the last line; that doesn't
change the bytes of the last line itself.

Exit codes: 0 when everything is clean, 2 for bad arguments,
validation failures, unreadable files, or malformed existing
lines. Concurrent writers aren't coordinated; appends are a single
write each, but that behavior is UNTESTED under real contention.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
TOKEN_RE = re.compile(r"^[^\s]+$")
VAULT_RESULTS = ("pass", "fail")
FIELDS = ("batch", "arm", "config_sha256", "task_id",
          "vault_result", "exit_class", "minutes", "recorded_at")
REQUIRED = FIELDS[:-1]


def _nonempty_string(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _parse_recorded_at(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("recorded_at must be an ISO 8601 string")
    text = value.strip()
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) \
        else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError(
            f"recorded_at isn't valid ISO 8601: {value!r}") from None
    if parsed.tzinfo is None:
        raise ValueError(
            "recorded_at must carry a timezone offset (or Z); "
            "a naive timestamp doesn't say when it happened")
    return parsed.astimezone(timezone.utc).isoformat() \
        .replace("+00:00", "Z")


def validate_record(record):
    """Return a normalized copy of one record, or raise ValueError.

    Unknown fields are rejected rather than carried along, so a
    typo'd field name can't silently drop data. The config hash is
    normalized to lowercase. exit_class is a free-form token with
    no spaces; this tool doesn't invent an enum for it, because
    the set of exit classes belongs to the harness, not the ledger.
    """
    if not isinstance(record, dict):
        raise ValueError("record must be a JSON object")
    unknown = sorted(set(record) - set(FIELDS))
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(unknown)}")
    missing = [f for f in REQUIRED if f not in record]
    if missing:
        raise ValueError(f"missing field(s): {', '.join(missing)}")

    normalized = {}
    for field in ("batch", "arm", "task_id"):
        normalized[field] = _nonempty_string(record, field)

    sha = record["config_sha256"]
    if not isinstance(sha, str) or not SHA256_RE.match(sha.strip()):
        raise ValueError(
            "config_sha256 must be exactly 64 hex characters")
    normalized["config_sha256"] = sha.strip().lower()

    vault = record["vault_result"]
    if not isinstance(vault, str) \
            or vault.strip().lower() not in VAULT_RESULTS:
        raise ValueError(
            f"vault_result must be one of {VAULT_RESULTS}, "
            f"got {vault!r}")
    normalized["vault_result"] = vault.strip().lower()

    exit_class = _nonempty_string(record, "exit_class")
    if not TOKEN_RE.match(exit_class):
        raise ValueError("exit_class must be one token, no spaces")
    normalized["exit_class"] = exit_class

    minutes = record["minutes"]
    if isinstance(minutes, bool) \
            or not isinstance(minutes, (int, float)):
        raise ValueError("minutes must be a number")
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("minutes must be finite and >= 0")
    normalized["minutes"] = minutes

    if record.get("recorded_at") is not None:
        normalized["recorded_at"] = _parse_recorded_at(
            record["recorded_at"])
    # Keep a stable field order in the file regardless of input.
    return {field: normalized[field] for field in FIELDS
            if field in normalized}


def read_ledger(path):
    """Return (records, malformed) for a ledger file.

    records are validated and normalized, in file order.
    malformed is a list of {"line": n, "error": str} for lines
    that couldn't be used. Raises OSError if the file can't be
    read at all (including not existing).
    """
    records = []
    malformed = []
    text = Path(path).read_text(encoding="utf-8")
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            malformed.append({"line": number,
                              "error": "blank line"})
            continue
        try:
            parsed = json.loads(line)
        except ValueError as error:
            malformed.append({"line": number,
                              "error": f"invalid JSON: {error}"})
            continue
        try:
            records.append(validate_record(parsed))
        except ValueError as error:
            malformed.append({"line": number, "error": str(error)})
    return records, malformed


def append_record(path, record):
    """Validate and append one record; return pre-existing errors.

    Creates the file (and parent directories) if needed. Never
    rewrites existing bytes. The returned malformed list describes
    lines that were already broken before this append.
    """
    normalized = validate_record(record)
    path = Path(path)
    malformed = []
    needs_newline = False
    if path.exists():
        _, malformed = read_ledger(path)
        raw = path.read_bytes()
        needs_newline = bool(raw) and not raw.endswith(b"\n")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(normalized, sort_keys=False) + "\n"
    payload = ("\n" + line if needs_newline else line).encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return malformed


def summarize_by_arm(records):
    """Per-arm counts, pass rate, and minutes. Pure function."""
    arms = {}
    for record in records:
        entry = arms.setdefault(record["arm"], {
            "arm": record["arm"],
            "runs": 0,
            "pass": 0,
            "fail": 0,
            "total_minutes": 0.0,
            "exit_classes": {},
            "batches": set(),
            "task_ids": set(),
        })
        entry["runs"] += 1
        entry[record["vault_result"]] += 1
        entry["total_minutes"] += record["minutes"]
        exit_class = record["exit_class"]
        entry["exit_classes"][exit_class] = \
            entry["exit_classes"].get(exit_class, 0) + 1
        entry["batches"].add(record["batch"])
        entry["task_ids"].add(record["task_id"])
    summary = []
    for arm in sorted(arms):
        entry = arms[arm]
        summary.append({
            "arm": arm,
            "runs": entry["runs"],
            "pass": entry["pass"],
            "fail": entry["fail"],
            "pass_rate": entry["pass"] / entry["runs"],
            "total_minutes": entry["total_minutes"],
            "mean_minutes": entry["total_minutes"] / entry["runs"],
            "batches": len(entry["batches"]),
            "distinct_task_ids": len(entry["task_ids"]),
            "exit_classes": dict(sorted(
                entry["exit_classes"].items())),
        })
    return summary


def _report_malformed(malformed, path):
    for item in malformed:
        print(f"warning: {path}: line {item['line']}: "
              f"{item['error']} (skipped)", file=sys.stderr)
    if malformed:
        print(f"warning: {path}: {len(malformed)} malformed "
              f"line(s); results cover valid records only",
              file=sys.stderr)


def _parse_minutes(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"minutes must be a number, got {text!r}") from None


def _add_file_argument(parser, suppress_default=False):
    # Subcommand copies use SUPPRESS so they don't clobber a
    # --file given before the subcommand with their own default.
    default = argparse.SUPPRESS if suppress_default \
        else "ledger.jsonl"
    parser.add_argument("--file", default=default,
                        help="ledger JSONL path "
                             "(default ledger.jsonl)")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Append-only JSONL run ledger.")
    _add_file_argument(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="append one run record")
    _add_file_argument(add, suppress_default=True)
    add.add_argument("--batch", required=True)
    add.add_argument("--arm", required=True)
    add.add_argument("--config-sha256", required=True)
    add.add_argument("--task-id", required=True)
    add.add_argument("--vault", required=True,
                     help="vault result: pass or fail")
    add.add_argument("--exit-class", required=True)
    add.add_argument("--minutes", required=True,
                     type=_parse_minutes)
    add.add_argument("--recorded-at",
                     help="ISO 8601 with timezone; default is "
                          "the current UTC time")

    listing = sub.add_parser("list", help="list records")
    _add_file_argument(listing, suppress_default=True)
    listing.add_argument("--batch")
    listing.add_argument("--arm")
    listing.add_argument("--vault", choices=VAULT_RESULTS)
    listing.add_argument("--exit-class")
    listing.add_argument("--json", action="store_true")

    summary = sub.add_parser(
        "summarize-by-arm", help="aggregate records by arm")
    _add_file_argument(summary, suppress_default=True)
    summary.add_argument("--batch",
                         help="only summarize this batch")
    summary.add_argument("--json", action="store_true")
    return parser


def _resolve_file(args):
    # --file may appear before or after the subcommand; the
    # subcommand copy wins only if it isn't the default while the
    # top-level one is set. argparse stores both in args.file, so
    # the later occurrence on the command line is what survives.
    return args.file


def main(argv=None):
    args = build_parser().parse_args(argv)
    path = _resolve_file(args)
    try:
        if args.command == "add":
            recorded_at = args.recorded_at or datetime.now(
                timezone.utc).isoformat().replace("+00:00", "Z")
            record = {
                "batch": args.batch,
                "arm": args.arm,
                "config_sha256": args.config_sha256,
                "task_id": args.task_id,
                "vault_result": args.vault,
                "exit_class": args.exit_class,
                "minutes": args.minutes,
                "recorded_at": recorded_at,
            }
            malformed = append_record(path, record)
            _report_malformed(malformed, path)
            print(f"added 1 record to {path}")
            return 2 if malformed else 0

        records, malformed = read_ledger(path)
        if args.command == "list":
            shown = [r for r in records
                     if (args.batch is None
                         or r["batch"] == args.batch)
                     and (args.arm is None
                          or r["arm"] == args.arm)
                     and (args.vault is None
                          or r["vault_result"] == args.vault)
                     and (args.exit_class is None
                          or r["exit_class"] == args.exit_class)]
            if args.json:
                print(json.dumps(
                    {"records": shown, "malformed": malformed},
                    indent=2, sort_keys=True))
            else:
                for record in shown:
                    print("\t".join([
                        record["batch"], record["arm"],
                        record["task_id"], record["vault_result"],
                        record["exit_class"],
                        str(record["minutes"]),
                        record["config_sha256"],
                        record.get("recorded_at", "-"),
                    ]))
                print(f"{len(shown)} record(s) shown, "
                      f"{len(records)} valid in file")
        else:  # summarize-by-arm
            scoped = [r for r in records
                      if args.batch is None
                      or r["batch"] == args.batch]
            summary = summarize_by_arm(scoped)
            if args.json:
                print(json.dumps(
                    {"by_arm": summary, "malformed": malformed},
                    indent=2, sort_keys=True))
            elif not summary:
                print("no valid records to summarize")
            else:
                for entry in summary:
                    exits = ", ".join(
                        f"{name}={count}" for name, count
                        in entry["exit_classes"].items())
                    print(
                        f"{entry['arm']}: runs={entry['runs']} "
                        f"pass={entry['pass']} "
                        f"fail={entry['fail']} "
                        f"pass_rate={entry['pass_rate']:.3f} "
                        f"total_minutes="
                        f"{entry['total_minutes']:.2f} "
                        f"mean_minutes={entry['mean_minutes']:.2f} "
                        f"batches={entry['batches']} "
                        f"distinct_task_ids="
                        f"{entry['distinct_task_ids']} "
                        f"exit_classes[{exits}]")
        _report_malformed(malformed, path)
        return 2 if malformed else 0
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
