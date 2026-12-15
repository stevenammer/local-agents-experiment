#!/usr/bin/env python3
"""Turn run_summary JSON into a sanitized markdown table.

Usage:
    python3 run_summary.py --json batch_dir/ > summary.json
    python3 run_summary_md.py summary.json -o summary.md
    python3 run_summary_md.py summary.json --mapping map.json
    cat summary.json | python3 run_summary_md.py -

Input is the JSON list run_summary.py prints with --json: one
object per task with task, exit_status, patch_bytes, steps, class,
minutes, and pass. The markdown table replaces every task id with
T1, T2, and so on, in input order. Original ids aren't written to
the markdown anywhere: string cells get scrubbed for any id that
shows up inside them, and pipes and newlines are escaped so a cell
can't break the table or smuggle a second row in.

The id mapping (T1 -> original id) is local-only. It's written
only when you ask for a file: --mapping PATH, or, when -o names an
output file, beside that file as <stem>.task_mapping.local.json.
It isn't written when the table goes to stdout and no --mapping is
given, and the tool says so on stderr instead of staying quiet.
Don't upload or share the mapping file; it's the one thing that
undoes the sanitizing.

A pass value of true prints as "vault pass", false as "vault
fail", and null as "-", because a missing verdict isn't a fail.
Missing keys and nulls print as "-". Rows that aren't objects, a
top level that isn't a list, or a row without a task id are bad
input (exit 2), since guessing which row is which would defeat
the point. A repeated task id reuses its T label and gets a
warning on stderr.

Exit codes: 0 = table written, 2 = bad input or an unwritable
output or mapping path.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

COLUMNS = ("task", "exit_status", "patch_bytes", "steps",
           "class", "minutes", "vault pass")


def build(rows):
    """(markdown, mapping, warnings) from run_summary JSON rows."""
    if not isinstance(rows, list):
        raise ValueError("input isn't a JSON list of rows")
    mapping = {}
    label_of = {}
    warnings = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("a row isn't a JSON object")
        task = row.get("task")
        if not isinstance(task, str) or not task.strip():
            raise ValueError("a row doesn't carry a task id")
        if task in label_of:
            warnings.append(
                f"task id repeats, so it reuses {label_of[task]}")
        else:
            label = f"T{len(mapping) + 1}"
            label_of[task] = label
            mapping[label] = task

    def cell(value):
        if value is None:
            return "-"
        text = str(value)
        # Scrub any original id hiding inside another cell.
        for original, label in label_of.items():
            text = text.replace(original, label)
        return text.replace("|", "\\|").replace("\n", " ") \
                   .replace("\r", " ")

    lines = [
        "Sanitized run summary. Task ids aren't shown; T labels "
        "stand in for them and the mapping stays in a separate "
        "local file.",
        "",
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "---|" * len(COLUMNS),
    ]
    for row in rows:
        verdict = row.get("pass")
        verdict_text = ("vault pass" if verdict is True else
                        "vault fail" if verdict is False else "-")
        minutes = row.get("minutes")
        minutes_text = (f"{minutes:.1f}"
                        if isinstance(minutes, (int, float))
                        and not isinstance(minutes, bool)
                        else cell(minutes))
        lines.append("| " + " | ".join([
            label_of[row["task"]],
            cell(row.get("exit_status")),
            cell(row.get("patch_bytes")),
            cell(row.get("steps")),
            cell(row.get("class")),
            minutes_text,
            verdict_text,
        ]) + " |")
    lines += [
        "",
        f"{len(rows)} task(s). Screening scale, so read it as "
        "signals, not evidence.",
    ]
    return "\n".join(lines) + "\n", mapping, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Sanitized markdown table from run_summary "
                    "--json output. Task ids become T1..Tn and "
                    "the mapping stays local.")
    parser.add_argument("input",
                        help="run_summary JSON file, or - for stdin")
    parser.add_argument("-o", "--output",
                        help="markdown output file (default stdout)")
    parser.add_argument("--mapping",
                        help="where to write the T label mapping "
                             "JSON; defaults beside --output as "
                             "<stem>.task_mapping.local.json")
    args = parser.parse_args(argv)

    try:
        raw = sys.stdin.read() if args.input == "-" else \
            Path(args.input).read_text(encoding="utf-8")
        rows = json.loads(raw)
    except (OSError, ValueError) as error:
        print(f"error: can't read input JSON: {error}",
              file=sys.stderr)
        return 2
    try:
        markdown, mapping, warnings = build(rows)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    mapping_path = args.mapping
    if mapping_path is None and args.output:
        out = Path(args.output)
        mapping_path = str(out.with_name(
            out.stem + ".task_mapping.local.json"))
    try:
        if args.output:
            Path(args.output).write_text(markdown, encoding="utf-8")
        else:
            sys.stdout.write(markdown)
        if mapping_path:
            Path(mapping_path).write_text(
                json.dumps(mapping, indent=2) + "\n",
                encoding="utf-8")
            print(f"mapping written to {mapping_path}; don't "
                  "share it, it's what undoes the sanitizing",
                  file=sys.stderr)
        else:
            print("no mapping file written; pass --mapping or -o "
                  "if you need to know which T label is which",
                  file=sys.stderr)
    except OSError as error:
        print(f"error: can't write output: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
