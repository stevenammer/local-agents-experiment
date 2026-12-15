#!/usr/bin/env python3
"""Per-repo, per-lane report from routes.csv rows and receipts lines.

Usage:
  report_by_repo.py [routes.csv] [receipts.tsv] [--routes FILE] [--receipts FILE]
                    [--output FILE]

Inputs (either one, or both; no input at all is an empty report, not an error):
  routes.csv   columns ts,task,repo,lane,outcome,rescued_by,minutes,
               session_id,tokens_json,gate,note (as written by route_log.py)
  receipts     one task per line, for example:
               my-task model=sonnet vault_rc=0 minutes=0 session=<id> patch_lines=13
               Optional keys repo=, lane= and rescued_by= are honoured if present.
               Tokens come from a sibling <session>.meter.json file next to the
               receipts file when one exists, or from inline token keys.

Rules that matter for reading the numbers:
  - A task appearing twice in the same source: the last row wins and the
    earlier rows are listed under Retries. They don't count in the table.
  - The same task in both sources isn't a retry. The routes row wins for
    repo, lane, outcome and rescued_by; the receipt only fills in tokens
    the routes row doesn't have.
  - Accepted means outcome "pass" (for a receipt-only task, vault_rc=0).
    A rescued pass still counts as accepted for its lane; the Rescued
    column is there so you can see how many of them needed help.
  - Tokens per accepted change is every final task's tokens in the group,
    failures included, divided by accepted tasks. Tokens are the sum of
    the four v1 meter totals only; a "total" field in tokens_json is ignored.
  - If any task in a group has unknown tokens, or nothing was accepted,
    tokens per accepted change shows n/a instead of a number that would
    understate the cost. An empty tokens_json on a local or kaggle lane
    with no session id counts as a known zero, since those lanes don't
    spend subscription tokens. An empty tokens_json with a session id
    means the meter didn't run, so that's unknown, not zero.

Python 3.10+, standard library only.
"""

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

TOKEN_KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
ZERO_TOKEN_LANES = {"local", "kaggle"}
UNKNOWN_REPO = "(unknown)"
_SAFE_SESSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


@dataclass
class Task:
    task: str
    repo: str
    lane: str
    outcome: str  # lower-case; only "pass" counts as accepted
    rescued_by: str = ""
    tokens: Optional[int] = None  # None means unknown, not zero
    source: str = ""  # "routes" or "receipts"
    ts: str = ""

    @property
    def accepted(self) -> bool:
        return self.outcome == "pass"


@dataclass
class Retry:
    task: str
    source: str
    detail: str


def token_total(data: object) -> Optional[int]:
    """Sum the four v1 token totals in a meter dict, or None if unknown.

    At least one of the four keys must be present; missing keys count as 0.
    A present key that isn't a non-negative int makes the whole thing
    unknown, so bad data can't quietly shrink the numerator.
    """
    if not isinstance(data, dict):
        return None
    if not any(key in data for key in TOKEN_KEYS):
        return None
    total = 0
    for key in TOKEN_KEYS:
        value = data.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return None
        total += value
    return total


def _tokens_from_json_text(text: str) -> Optional[int]:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return token_total(json.loads(text))
    except ValueError:
        return None


def _known_zero(lane: str, session_id: str) -> Optional[int]:
    """Empty token data is a known zero only for no-session local lanes."""
    if lane.strip().lower() in ZERO_TOKEN_LANES and not session_id.strip():
        return 0
    return None


def parse_routes(text: str) -> List[Task]:
    """Parse routes.csv text into tasks, in file order. Blank task = skipped."""
    tasks = []
    if not text.strip():
        return tasks
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        if not row:
            continue
        get = lambda name: (row.get(name) or "").strip()
        name = get("task")
        if not name:
            continue
        lane = get("lane") or "(unknown)"
        tokens = _tokens_from_json_text(get("tokens_json"))
        if tokens is None and not get("tokens_json"):
            tokens = _known_zero(lane, get("session_id"))
        tasks.append(
            Task(
                task=name,
                repo=get("repo") or UNKNOWN_REPO,
                lane=lane,
                outcome=get("outcome").lower(),
                rescued_by=get("rescued_by"),
                tokens=tokens,
                source="routes",
                ts=get("ts"),
            )
        )
    return tasks


def parse_receipts(
    text: str,
    meter_lookup: Optional[Callable[[str], Optional[int]]] = None,
) -> List[Task]:
    """Parse receipts lines into tasks, in file order.

    meter_lookup(session_id) returns a token total or None. The CLI passes
    one that reads a sibling <session>.meter.json; tests can pass their own.
    """
    tasks = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        if "=" in name:  # no leading task name, can't key this row
            continue
        fields: Dict[str, str] = {}
        for part in parts[1:]:
            if "=" in part:
                key, value = part.split("=", 1)
                fields[key.strip()] = value.strip()
        lane = fields.get("lane") or fields.get("model") or "(unknown)"
        vault_rc = fields.get("vault_rc", "")
        if vault_rc == "0":
            outcome = "pass"
        elif vault_rc.lstrip("-").isdigit():
            outcome = "fail"
        else:
            outcome = ""  # missing or unreadable: not a pass, not counted as one
        session = fields.get("session", "")
        tokens: Optional[int] = None
        inline = {}
        for key in TOKEN_KEYS:
            if key in fields:
                try:
                    inline[key] = int(fields[key])
                except ValueError:
                    inline[key] = fields[key]  # token_total will reject it
        if inline:
            tokens = token_total(inline)
        if tokens is None and session and meter_lookup is not None:
            tokens = meter_lookup(session)
        if tokens is None and not inline:
            tokens = _known_zero(lane, session)
        tasks.append(
            Task(
                task=name,
                repo=fields.get("repo") or UNKNOWN_REPO,
                lane=lane,
                outcome=outcome,
                rescued_by=fields.get("rescued_by", ""),
                tokens=tokens,
                source="receipts",
            )
        )
    return tasks


def dedupe(tasks: Sequence[Task]) -> Tuple[Dict[str, Task], List[Retry]]:
    """Last row wins per task; earlier rows come back as retries, in order."""
    final: Dict[str, Task] = {}
    retries: List[Retry] = []
    for task in tasks:
        earlier = final.get(task.task)
        if earlier is not None:
            detail = "%s/%s outcome=%s" % (
                earlier.repo,
                earlier.lane,
                earlier.outcome or "(none)",
            )
            if earlier.ts:
                detail += " ts=%s" % earlier.ts
            retries.append(Retry(task=earlier.task, source=earlier.source, detail=detail))
        final[task.task] = task
    return final, retries


def merge(
    route_tasks: Sequence[Task], receipt_tasks: Sequence[Task]
) -> Tuple[List[Task], List[Retry]]:
    """Dedupe each source, then merge by task with routes taking precedence."""
    routes, route_retries = dedupe(route_tasks)
    receipts, receipt_retries = dedupe(receipt_tasks)
    merged: Dict[str, Task] = dict(receipts)
    for name, task in routes.items():
        receipt = receipts.get(name)
        if task.tokens is None and receipt is not None:
            task = Task(
                task=task.task,
                repo=task.repo,
                lane=task.lane,
                outcome=task.outcome,
                rescued_by=task.rescued_by,
                tokens=receipt.tokens,
                source=task.source,
                ts=task.ts,
            )
        merged[name] = task
    return list(merged.values()), route_retries + receipt_retries


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _format_tokens_per_accepted(tasks: Sequence[Task]) -> str:
    accepted = sum(1 for task in tasks if task.accepted)
    if accepted == 0:
        return "n/a"
    if any(task.tokens is None for task in tasks):
        return "n/a"
    value = sum(task.tokens or 0 for task in tasks) / accepted
    rendered = "%.1f" % value
    if rendered.endswith(".0"):
        rendered = rendered[:-2]
    whole, dot, frac = rendered.partition(".")
    whole = format(int(whole), ",")
    return whole + (dot + frac if dot else "")


def render_report(tasks: Sequence[Task], retries: Sequence[Retry]) -> str:
    groups: Dict[Tuple[str, str], List[Task]] = defaultdict(list)
    for task in tasks:
        groups[(task.repo, task.lane)].append(task)

    lines = [
        "| Repo | Lane | Tasks | Accepted | Pass rate | Tokens per accepted change | Rescued |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for repo, lane in sorted(groups):
        group = groups[(repo, lane)]
        accepted = sum(1 for task in group if task.accepted)
        rescued = sum(1 for task in group if task.rescued_by)
        pass_rate = "%.1f%%" % (100.0 * accepted / len(group))
        lines.append(
            "| %s | %s | %d | %d | %s | %s | %d |"
            % (
                _escape(repo),
                _escape(lane),
                len(group),
                accepted,
                pass_rate,
                _format_tokens_per_accepted(group),
                rescued,
            )
        )
    if not groups:
        lines.append("")
        lines.append("No tasks.")
    lines.append("")
    lines.append("## Retries (earlier rows, not counted)")
    lines.append("")
    if retries:
        for retry in retries:
            lines.append(
                "- %s (%s): %s" % (_escape(retry.task), retry.source, _escape(retry.detail))
            )
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def build_report(
    routes_text: Optional[str] = None,
    receipts_text: Optional[str] = None,
    meter_lookup: Optional[Callable[[str], Optional[int]]] = None,
) -> str:
    """Build the markdown report from raw input text. Empty in, empty table out."""
    route_tasks = parse_routes(routes_text) if routes_text else []
    receipt_tasks = parse_receipts(receipts_text, meter_lookup) if receipts_text else []
    tasks, retries = merge(route_tasks, receipt_tasks)
    return render_report(tasks, retries)


def _sibling_meter_lookup(receipts_path: Path) -> Callable[[str], Optional[int]]:
    folder = receipts_path.resolve().parent

    def lookup(session_id: str) -> Optional[int]:
        if not _SAFE_SESSION.match(session_id) or ".." in session_id:
            return None
        meter_file = folder / (session_id + ".meter.json")
        try:
            return token_total(json.loads(meter_file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None

    return lookup


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Markdown table per repo and lane from routes.csv and/or receipts."
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="input files; .csv is read as routes, anything else as receipts",
    )
    parser.add_argument("--routes", action="append", default=[], metavar="FILE")
    parser.add_argument("--receipts", action="append", default=[], metavar="FILE")
    parser.add_argument("--output", metavar="FILE", help="write here instead of stdout")
    args = parser.parse_args(argv)

    route_files = list(args.routes)
    receipt_files = list(args.receipts)
    for name in args.inputs:
        if name.lower().endswith(".csv"):
            route_files.append(name)
        else:
            receipt_files.append(name)

    route_tasks: List[Task] = []
    receipt_tasks: List[Task] = []
    for name in route_files + receipt_files:
        if not Path(name).is_file():
            print("report_by_repo: no such file: %s" % name, file=sys.stderr)
            return 2
    for name in route_files:
        route_tasks.extend(parse_routes(Path(name).read_text(encoding="utf-8", errors="ignore")))
    for name in receipt_files:
        path = Path(name)
        receipt_tasks.extend(
            parse_receipts(
                path.read_text(encoding="utf-8", errors="ignore"),
                meter_lookup=_sibling_meter_lookup(path),
            )
        )

    tasks, retries = merge(route_tasks, receipt_tasks)
    report = render_report(tasks, retries)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
