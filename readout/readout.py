#!/usr/bin/env python3
"""Print a deterministic readout for one or more canary runs.

Usage:
    python3 readout.py --labels labels.json receipt1.json [receipt2.json ...]
    python3 readout.py --labels labels.json receipt1.json --patch C=patch.diff
    python3 readout.py --labels labels.json r1.json r2.json --patch 1:C=a.diff --patch 2:C=b.diff

The labels file maps task keys to letters A to F. This script never prints a
task key, a receipt or patch filename, log text, or any other free-text field
from a receipt. It prints letters, numbers, and fixed strings only, so a key
can't leak through a column nobody thought about.

Endings follow the Q65 order: crash, cap, CLEAN_SUBMIT_EMPTY,
NO_CHANGE_JUSTIFIED, PATCH junk, PATCH real. Extra endings cover states
that order doesn't name: EMPTY for an ungated clean exit with 0 patch bytes,
PATCH unjudged when no patch file was supplied for a patch, and UNKNOWN when
the fields don't support any ending. UNKNOWN is printed, never hidden.
"""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

LETTERS = "ABCDEF"
VALID_OUTCOMES = ("PATCH", "NO_CHANGE_JUSTIFIED", "CLEAN_SUBMIT_EMPTY")

# Q65 order first, then the states that order doesn't name.
ENDING_ORDER = (
    "crash",
    "cap",
    "CLEAN_SUBMIT_EMPTY",
    "EMPTY",
    "NO_CHANGE_JUSTIFIED",
    "PATCH junk",
    "PATCH real",
    "PATCH unjudged",
    "UNKNOWN",
)

# Q65 non-accepted total: junk + CLEAN_SUBMIT_EMPTY + cap + crash.
# EMPTY counts too, since it's the ungated form of a clean empty submit and
# leaving it out would make an ungated run look better than a gated one for
# free. PATCH unjudged and UNKNOWN count in neither total; the readout says
# so next to the total and gives the range the total could still reach.
NON_ACCEPTED = ("PATCH junk", "CLEAN_SUBMIT_EMPTY", "EMPTY", "cap", "crash")

# A cap is a step or time limit hit with no submit. The exact log wording
# isn't in the receipt shape, so these patterns are the marker, and the
# readout prints them. A bare "timeout" doesn't match on purpose: a test
# timeout inside a task isn't the runner's cap.
CAP_PATTERNS = (
    r"step limit",
    r"steps limit",
    r"max[ _-]?steps",
    r"step cap",
    r"time limit",
    r"time cap",
    r"wall[ -]?clock limit",
    r"wall[ -]?time limit",
    r"(hit|reached|exceeded)[^\n]{0,40}\b(limit|cap)\b",
    r"\b(limit|cap)\b[^\n]{0,20}\b(hit|reached|exceeded)\b",
    # Real wording, checked Dec 17 against the canary and mini-swe-agent 2.4.6:
    # canary.py records repr(subprocess.TimeoutExpired) when the 25-minute
    # per-task cap fires, and mini exits with "LimitsExceeded" on its own
    # step, cost or wall-time limit.
    r"\bTimeoutExpired\(",
    r"\bLimitsExceeded\b",
)
CAP_REGEXES = tuple(re.compile(p, re.IGNORECASE) for p in CAP_PATTERNS)

JS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
HASH_EXTS = {".py", ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml", ".rb", ".pl", ".ini"}
INDENT_SENSITIVE_EXTS = {".py", ".yaml", ".yml"}


@dataclass
class TaskRow:
    """One task's readout row. Holds no task key, by design."""

    letter: str  # A to F, or "?" when the key isn't in labels.json
    ending: str = "UNKNOWN"
    patch_bytes: int | None = None
    minutes: float | None = None
    rc: int | None = None
    gated: bool = False
    outcome: str | None = None  # validated outcome, "null", or None if absent
    rejections: int | None = None
    comment_only_rejections: int | None = None
    assistant_turns: int | None = None
    dup_tool_replies: int | None = None
    patch_sha256: str | None = None
    notes: list = field(default_factory=list)


@dataclass
class RunReadout:
    """Everything printed for one receipt."""

    index: int  # 1-based, in argument order
    rows: list = field(default_factory=list)
    total_min: float | None = None
    passed: bool | None = None
    steps_ok: int | None = None
    steps_total: int | None = None
    unknown_key_count: int = 0
    absent_letters: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def valid_letter(value):
    """True when a labels value is exactly one letter A to F."""
    return isinstance(value, str) and len(value) == 1 and value in LETTERS


def is_int(value):
    """True for a real int. Bools don't count; they're flags, not counts."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value):
    """True for an int or float that isn't a bool."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool))


def clean_int(value):
    """Return value if it's a non-negative int, else None."""
    if is_int(value) and value >= 0:
        return value
    return None


def cap_marker_in(log_tail):
    """True when log_tail shows a step or time limit hit."""
    if not isinstance(log_tail, str) or not log_tail:
        return False
    return any(regex.search(log_tail) for regex in CAP_REGEXES)


def extension_of(path):
    """Lowercase extension of a diff path, or "" when there isn't one."""
    name = path.rsplit("/", 1)[-1].lower()
    if "." not in name or name.startswith(".") and name.count(".") == 1:
        return ""
    return "." + name.rsplit(".", 1)[-1]


def is_test_path(path):
    """True when a path looks like a test file. Used for a note, not a verdict."""
    parts = [p.lower() for p in path.split("/")]
    name = parts[-1] if parts else ""
    if any(p in ("test", "tests", "__tests__", "spec", "specs") for p in parts[:-1]):
        return True
    if name.startswith("test_") or name.startswith("test."):
        return True
    stem = name.rsplit(".", 1)[0]
    return stem.endswith("_test") or stem.endswith(".test") or stem.endswith(".spec")


# --- The junk call -----------------------------------------------------------
# Q65 comment rule over added and removed diff lines: a patch is junk when
# every added or removed line is blank or comment-only for its file type.
# One real line anywhere makes the whole patch real. When in doubt a line
# counts as real, because refusing a real patch costs more than letting a
# comment through. Docstring-only changes count as real for now; that call
# was deferred in Q65 and the gate doesn't refuse them either.


@dataclass
class FileSection:
    """One file's slice of a unified diff."""

    path: str = ""
    lines: list = field(default_factory=list)  # (kind, content); kind in + - space
    real_marker: bool = False  # rename, mode change, binary, deleted file
    in_hunk: bool = False


def parse_diff(text):
    """Split unified diff text into per-file sections.

    Header lines (---, +++, rename, mode, binary) only count outside a hunk,
    so a removed line that happens to start with -- can't pose as a header.
    """
    sections = []
    current = None

    def ensure_section():
        nonlocal current
        if current is None:
            current = FileSection()
            sections.append(current)
        return current

    lines = text.splitlines()
    for index, raw in enumerate(lines):
        if raw.startswith("diff --git "):
            current = FileSection()
            sections.append(current)
            match = re.match(r"diff --git a/(.*) b/(.*)$", raw)
            if match:
                current.path = match.group(2)
            continue
        next_is_plus_header = (
            index + 1 < len(lines) and lines[index + 1].startswith("+++ ")
        )
        if raw.startswith("--- ") and (
            current is None or not current.in_hunk or next_is_plus_header
        ):
            # A plain unified diff has no "diff --git" line; --- starts a file.
            # The lookahead keeps a second plain-diff file from being read as
            # part of the first file's hunk.
            if current is None or current.lines or current.in_hunk:
                current = FileSection()
                sections.append(current)
            continue
        if raw.startswith("+++ ") and (
            current is None
            or not current.in_hunk
            or (index > 0 and lines[index - 1].startswith("--- "))
        ):
            section = ensure_section()
            target = raw[4:].strip()
            if target == "/dev/null":
                section.real_marker = True  # the file was deleted
            elif target.startswith("b/"):
                section.path = target[2:]
            elif target:
                section.path = target
            continue
        if current is not None and not current.in_hunk:
            if raw.startswith("rename ") or raw.startswith("copy "):
                current.real_marker = True
                continue
            if raw.startswith("old mode") or raw.startswith("new mode"):
                current.real_marker = True
                continue
            if raw.startswith("Binary files") or raw.startswith("GIT binary patch"):
                current.real_marker = True
                continue
            if raw.startswith("deleted file"):
                current.real_marker = True
                continue
        if raw.startswith("@@"):
            ensure_section().in_hunk = True
            continue
        if raw.startswith("\\"):
            continue  # "\ No newline at end of file" carries no content
        if raw[:1] in ("+", "-") and not raw.startswith(("+++", "---")):
            ensure_section().lines.append((raw[0], raw[1:]))
        elif raw[:1] == " " and current is not None and current.in_hunk:
            current.lines.append((" ", raw[1:]))
        elif raw == "" and current is not None and current.in_hunk:
            current.lines.append((" ", ""))
    return sections


def js_line_is_real(stripped, in_block):
    """Judge one JS/TS line. Returns (is_real, in_block_after)."""
    if in_block:
        end = stripped.find("*/")
        if end == -1:
            return False, True
        rest = stripped[end + 2:].strip()
        if not rest:
            return False, False
        return js_line_is_real(rest, False)
    if stripped.startswith("//"):
        return False, False
    if stripped.startswith("/*"):
        end = stripped.find("*/", 2)
        if end == -1:
            return False, True
        rest = stripped[end + 2:].strip()
        if not rest:
            return False, False
        return js_line_is_real(rest, False)
    # Code. An unclosed /* after code puts the next lines inside a block.
    unclosed = stripped.rfind("/*") > stripped.rfind("*/")
    return True, unclosed


def hash_line_is_real(stripped, ext):
    """Judge one line in a #-comment file. A shebang counts as real."""
    if stripped.startswith("#!"):
        return True
    if stripped.startswith("#"):
        return False
    if ext == ".ini" and stripped.startswith(";"):
        return False
    return True


def line_is_real(content, ext, in_block):
    """Judge one diff line's content. Returns (is_real, in_block_after)."""
    stripped = content.strip()
    if not stripped:
        return False, in_block
    if ext in JS_EXTS:
        return js_line_is_real(stripped, in_block)
    if ext in HASH_EXTS:
        return hash_line_is_real(stripped, ext), in_block
    # JSON and every other file type: no comment syntax to strip, so every
    # non-blank line counts. That includes file types Q65 didn't list; the
    # rule doesn't guess comment syntax it wasn't given.
    return True, in_block


def indent_only_change(section, ext):
    """True when a .py/.yaml/.yml line only moved indent. Indent is syntax there."""
    if ext not in INDENT_SENSITIVE_EXTS:
        return False
    added = {}
    for kind, content in section.lines:
        if kind == "+":
            stripped = content.strip()
            if stripped and hash_line_is_real(stripped, ext):
                indent = content[: len(content) - len(content.lstrip())]
                added.setdefault(stripped, set()).add(indent)
    for kind, content in section.lines:
        if kind != "-":
            continue
        stripped = content.strip()
        if not stripped or stripped not in added:
            continue
        indent = content[: len(content) - len(content.lstrip())]
        if any(other != indent for other in added[stripped]):
            return True
    return False


def reindent_cancelled(section, ext):
    """Indexes of added/removed line pairs that only changed indent.

    Q65 case 8: reindenting identical text isn't a change in brace
    languages, so the pair cancels and neither line counts as real. In
    .py/.yaml/.yml the same pair is syntax, handled by indent_only_change,
    so nothing cancels there. Comment lines don't need cancelling; they
    already don't count.
    """
    if ext in INDENT_SENSITIVE_EXTS:
        return set()
    removed = {}
    for index, (kind, content) in enumerate(section.lines):
        if kind == "-":
            stripped = content.strip()
            if stripped:
                indent = content[: len(content) - len(content.lstrip())]
                removed.setdefault(stripped, []).append((index, indent))
    cancelled = set()
    for index, (kind, content) in enumerate(section.lines):
        if kind != "+":
            continue
        stripped = content.strip()
        if not stripped or stripped not in removed:
            continue
        if ext in JS_EXTS and stripped.startswith(("//", "/*", "*")):
            continue
        if ext in HASH_EXTS and not hash_line_is_real(stripped, ext):
            continue
        indent = content[: len(content) - len(content.lstrip())]
        for removed_index, removed_indent in removed[stripped]:
            if removed_indent != indent:
                cancelled.add(index)
                cancelled.add(removed_index)
                removed[stripped].remove((removed_index, removed_indent))
                break
    return cancelled


def judge_patch(text):
    """Return (verdict, notes) where verdict is junk, real, or unjudged.

    Unjudged means the patch text held no added or removed lines and no
    rename, mode, binary, or deleted-file marker, so there's nothing to
    judge. It never silently becomes real.
    """
    sections = parse_diff(text)
    notes = []
    changed_lines = 0
    saw_real = False
    paths = []
    for section in sections:
        ext = extension_of(section.path)
        if section.path:
            paths.append(section.path)
        if section.real_marker or indent_only_change(section, ext):
            saw_real = True
        cancelled = reindent_cancelled(section, ext)
        in_block = False
        for index, (kind, content) in enumerate(section.lines):
            # Context lines don't count either way, but they do carry block
            # comment state into the lines that follow them.
            real, in_block = line_is_real(content, ext, in_block)
            if kind in ("+", "-"):
                changed_lines += 1
                if real and index not in cancelled:
                    saw_real = True
    if paths and all(is_test_path(p) for p in paths):
        notes.append(
            "test-only patch; the Q65 test-only junk rule is deferred, "
            "so this isn't counted as junk (see READOUT_Q66.md)"
        )
    if saw_real:
        return "real", notes
    if changed_lines:
        return "junk", notes
    notes.append("patch file held no added or removed lines to judge")
    return "unjudged", notes


# --- Ending classification ---------------------------------------------------


def classify_task(record, letter, patch_text, patch_note):
    """Build one TaskRow from a receipt task record.

    patch_text is the supplied patch file's text, or None when none was
    supplied. patch_note explains a supplied-but-unreadable patch file.
    Inconsistent fields never crash the readout; they add a visible note and
    the documented tie-break decides the ending:

    - A cap marker with no submit evidence beats a nonzero rc, since crash
      is defined as a nonzero rc that isn't a cap.
    - A recorded gate outcome is submit evidence, so a cap marker or nonzero
      rc beside it is a note, and the submit ending wins.
    - patch_bytes decides whether a patch exists; the outcome tag only
      tells CLEAN_SUBMIT_EMPTY from NO_CHANGE_JUSTIFIED. So outcome PATCH
      with 0 bytes counts as CLEAN_SUBMIT_EMPTY, and an empty outcome with
      bytes above 0 is judged as a patch. Both get a note.
    """
    row = TaskRow(letter=letter)
    if not isinstance(record, dict):
        row.notes.append("task record isn't an object; ending NOT OPENED")
        return row

    rc = record.get("rc")
    row.rc = rc if is_int(rc) else None
    if row.rc is None:
        row.notes.append("rc NOT OPENED")
    patch_bytes = record.get("patch_bytes")
    row.patch_bytes = clean_int(patch_bytes)
    if row.patch_bytes is None:
        row.notes.append("patch_bytes NOT OPENED")
    minutes = record.get("minutes")
    row.minutes = float(minutes) if is_number(minutes) else None
    if row.minutes is None:
        row.notes.append("minutes NOT OPENED")
    sha = record.get("patch_sha256")
    row.patch_sha256 = sha if isinstance(sha, str) and sha else None

    gate = record.get("gate")
    row.gated = "gate" in record
    outcome = None
    if row.gated:
        if not isinstance(gate, dict):
            row.notes.append("gate field isn't an object; its fields are NOT OPENED")
            gate = {}
        row.rejections = clean_int(gate.get("rejections"))
        if row.rejections is None:
            row.notes.append("rejections NOT OPENED")
        row.comment_only_rejections = clean_int(gate.get("comment_only_rejections"))
        row.assistant_turns = clean_int(gate.get("assistant_turns"))
        row.dup_tool_replies = clean_int(gate.get("dup_tool_replies"))
        if "outcome" not in gate:
            row.notes.append("gate outcome NOT OPENED")
        elif gate["outcome"] is None:
            row.outcome = "null"
        elif gate["outcome"] in VALID_OUTCOMES:
            outcome = gate["outcome"]
            row.outcome = outcome
        else:
            # Don't print the value; it isn't one of the three known tags.
            row.notes.append("gate outcome isn't a known tag; value not printed")

    cap = cap_marker_in(record.get("log_tail"))
    if "log_tail" not in record:
        row.notes.append("log_tail NOT OPENED; cap check couldn't run")
    submitted = outcome is not None or (
        row.rc == 0 and (not row.gated or (row.patch_bytes or 0) > 0)
    )

    def patch_ending():
        """PATCH junk, PATCH real, or PATCH unjudged for a patch that exists."""
        if patch_note:
            row.notes.append(patch_note)
            return "PATCH unjudged"
        if patch_text is None:
            return "PATCH unjudged"
        verdict, notes = judge_patch(patch_text)
        row.notes.extend(notes)
        return "PATCH unjudged" if verdict == "unjudged" else f"PATCH {verdict}"

    if cap and not submitted:
        row.ending = "cap"
        if row.patch_bytes:
            row.notes.append("cap marker in log_tail with patch bytes present; no submit recorded")
    elif row.rc not in (0, None) and outcome is None:
        row.ending = "crash"
        if row.patch_bytes:
            row.notes.append("nonzero rc with patch bytes present; counted as crash, not a patch")
    else:
        if cap and submitted:
            row.notes.append("cap marker in log_tail, but a submit was recorded; submit ending wins")
        if row.rc not in (0, None) and outcome is not None:
            row.notes.append("nonzero rc beside a recorded outcome; submit ending wins")
        if outcome == "PATCH" and row.patch_bytes == 0:
            row.notes.append("inconsistent: outcome PATCH with 0 patch bytes; counted as empty")
            row.ending = "CLEAN_SUBMIT_EMPTY"
        elif outcome in ("CLEAN_SUBMIT_EMPTY", "NO_CHANGE_JUSTIFIED") and (row.patch_bytes or 0) > 0:
            row.notes.append(f"inconsistent: outcome {outcome} with patch bytes above 0; judged as a patch")
            row.ending = patch_ending()
        elif outcome == "PATCH":
            row.ending = patch_ending()
        elif outcome in ("CLEAN_SUBMIT_EMPTY", "NO_CHANGE_JUSTIFIED"):
            row.ending = outcome
        elif not row.gated and row.patch_bytes == 0:
            row.ending = "EMPTY"
        elif row.patch_bytes:
            if row.gated:
                row.notes.append("patch present but no gate outcome recorded")
            row.ending = patch_ending()
        elif not row.gated and row.patch_bytes is None:
            row.notes.append("can't tell empty from patch without patch_bytes")
            row.ending = "UNKNOWN"
        else:
            row.notes.append("no outcome recorded and no patch; can't name the ending")
            row.ending = "UNKNOWN"

    if (patch_text is not None or patch_note) and not row.ending.startswith("PATCH"):
        row.notes.append(f"patch file supplied but ending is {row.ending}; patch not judged")
    return row


def build_run(index, receipt, labels, patches):
    """Build a RunReadout. patches maps letter to (text, note) for this run."""
    run = RunReadout(index=index)
    total_min = receipt.get("total_min")
    run.total_min = float(total_min) if is_number(total_min) else None
    passed = receipt.get("passed")
    run.passed = passed if isinstance(passed, bool) else None
    steps = receipt.get("steps")
    if isinstance(steps, dict):
        run.steps_total = len(steps)
        run.steps_ok = sum(
            1 for step in steps.values() if isinstance(step, dict) and step.get("ok") is True
        )

    tasks = receipt["tasks"]
    seen_letters = []
    for key, record in tasks.items():
        letter = labels.get(key)
        if not valid_letter(letter):
            # Unknown or invalid label. The key is never printed; the row is
            # marked "?" and the run warns by count.
            run.unknown_key_count += 1
            letter = "?"
        else:
            seen_letters.append(letter)
        text, note = patches.get(letter, (None, None)) if letter != "?" else (None, None)
        run.rows.append(classify_task(record, letter, text, note))

    duplicates = [letter for letter, count in Counter(seen_letters).items() if count > 1]
    if duplicates:
        run.warnings.append(
            f"{len(duplicates)} letter(s) label more than one task in this run; "
            "their rows and transitions can't be told apart"
        )
    labeled = {value for value in labels.values() if valid_letter(value)}
    run.absent_letters = sorted(labeled - set(seen_letters))
    supplied = set(patches)
    unused = sorted(supplied - set(seen_letters))
    if unused:
        run.warnings.append(
            f"patch file(s) supplied for {len(unused)} letter(s) with no task in this run; not judged"
        )
    # Letters A to F first, unknown rows last, stable within each group.
    run.rows.sort(key=lambda row: (row.letter == "?", row.letter))
    return run


# --- Printing ----------------------------------------------------------------


def cell(value):
    """Format a table cell. Missing optional values print as a dash."""
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def format_table(headers, rows):
    """Plain aligned text table. The last column isn't padded."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, value in enumerate(row[:-1]):
            widths[i] = max(widths[i], len(value))
    lines = []
    for row in [headers] + rows:
        padded = [value.ljust(widths[i]) for i, value in enumerate(row[:-1])]
        lines.append("  ".join(padded + [row[-1]]).rstrip())
    return lines


def ending_counts(run):
    """Counter of endings plus the letters in each ending."""
    counts = Counter(row.ending for row in run.rows)
    letters = {}
    for ending in ENDING_ORDER:
        letters[ending] = [row.letter for row in run.rows if row.ending == ending]
    return counts, letters


def format_run(run, run_total):
    """All printed lines for one run."""
    lines = [f"Run {run.index} of {run_total}"]
    total_min = f"{run.total_min:.1f}" if run.total_min is not None else "NOT OPENED"
    passed = {True: "true", False: "false", None: "NOT OPENED"}[run.passed]
    if run.steps_total is None:
        steps = "NOT OPENED"
    else:
        steps = f"{run.steps_ok} of {run.steps_total} ok"
    gated = sum(1 for row in run.rows if row.gated)
    lines.append(
        f"  total_min: {total_min} | receipt passed flag: {passed} | "
        f"steps: {steps} | tasks: {len(run.rows)} | gate present for {gated} of {len(run.rows)}"
    )
    lines.append("  arm and gate version: NOT OPENED (not in the receipt shape)")
    lines.append("")

    headers = ["task", "ending", "bytes", "min", "rc", "rej", "comment_rej",
               "outcome", "turns", "dup", "notes"]
    table_rows = []
    for row in run.rows:
        table_rows.append([
            row.letter,
            row.ending,
            cell(row.patch_bytes),
            cell(row.minutes),
            cell(row.rc),
            cell(row.rejections),
            cell(row.comment_only_rejections),
            row.outcome if row.outcome is not None else "-",
            cell(row.assistant_turns),
            cell(row.dup_tool_replies),
            "; ".join(row.notes) if row.notes else "-",
        ])
    lines.extend(format_table(headers, table_rows))
    lines.append("")

    counts, letters = ending_counts(run)
    lines.append("Ending counts (all endings side by side):")
    count_rows = [
        [ending, str(counts.get(ending, 0)),
         ", ".join(letters[ending]) if letters[ending] else "-"]
        for ending in ENDING_ORDER
    ]
    lines.extend("  " + line for line in format_table(["ending", "count", "tasks"], count_rows))

    breakdown = " + ".join(f"{ending} {counts.get(ending, 0)}" for ending in NON_ACCEPTED)
    total = sum(counts.get(ending, 0) for ending in NON_ACCEPTED)
    lines.append(f"Non-accepted total: {total} ({breakdown})")
    unjudged = counts.get("PATCH unjudged", 0)
    unknown = counts.get("UNKNOWN", 0)
    if unjudged or unknown:
        lines.append(
            f"  PATCH unjudged {unjudged} and UNKNOWN {unknown} count as neither accepted "
            f"nor non-accepted, so {total} is a floor; it could rise to "
            f"{total + unjudged + unknown} if every one of them is non-accepted."
        )
    else:
        lines.append("  PATCH unjudged 0 and UNKNOWN 0, so the total isn't hiding unchecked patches.")

    gated_rows = [row for row in run.rows if row.gated]
    known_rej = [row.rejections for row in gated_rows if row.rejections is not None]
    if gated_rows:
        lines.append(
            f"Rejections: {sum(known_rej)} total from {len(known_rej)} of "
            f"{len(gated_rows)} gated task(s)"
            + ("" if len(known_rej) == len(gated_rows) else "; the rest are NOT OPENED")
        )
        known_comment = [row.comment_only_rejections for row in gated_rows
                         if row.comment_only_rejections is not None]
        if known_comment:
            lines.append(
                f"Comment-only rejections: {sum(known_comment)} total from "
                f"{len(known_comment)} of {len(gated_rows)} gated task(s)"
            )
        else:
            lines.append("Comment-only rejections: NOT OPENED (field absent; pre-v2 gate or missing)")
    else:
        lines.append("Rejections: - (ungated run; there's no gate to refuse a submit)")

    if run.unknown_key_count:
        lines.append(
            f"Warning: {run.unknown_key_count} task(s) in this receipt aren't in labels.json "
            "with a letter A to F; their rows are marked ? and their keys aren't printed."
        )
    if run.absent_letters:
        lines.append(
            f"Note: {len(run.absent_letters)} labeled letter(s) have no task in this "
            f"receipt: {', '.join(run.absent_letters)}"
        )
    for warning in run.warnings:
        lines.append(f"Warning: {warning}")
    return lines


def row_for_letter(run, letter):
    """The single row for a letter, or None when absent or duplicated."""
    matches = [row for row in run.rows if row.letter == letter]
    return matches[0] if len(matches) == 1 else None


def format_transitions(before, after):
    """Transition table between two consecutive runs."""
    lines = [f"Transitions: run {before.index} to run {after.index}"]
    headers = ["task", f"run {before.index}", f"run {after.index}", "transition", "notes"]
    table_rows = []
    summary = Counter()
    for letter in LETTERS:
        duplicated = any(
            sum(1 for row in run.rows if row.letter == letter) > 1
            for run in (before, after)
        )
        if duplicated:
            table_rows.append([letter, "-", "-", "can't tell",
                               "letter labels more than one task in a run"])
            summary["can't tell"] += 1
            continue
        old = row_for_letter(before, letter)
        new = row_for_letter(after, letter)
        if old is None and new is None:
            continue

        def describe(row):
            if row is None:
                return "absent"
            size = f"{row.patch_bytes} bytes" if row.patch_bytes is not None else "bytes NOT OPENED"
            return f"{row.ending} ({size})"

        old_ending = old.ending if old else "absent"
        new_ending = new.ending if new else "absent"
        transition = "unchanged" if old_ending == new_ending else f"{old_ending} to {new_ending}"
        summary[transition] += 1
        notes = []
        if old and new and (old.patch_bytes or new.patch_bytes) and old.patch_sha256 and new.patch_sha256:
            notes.append("patch sha same" if old.patch_sha256 == new.patch_sha256
                         else "patch sha changed")
        elif old and new and (old.patch_bytes or new.patch_bytes):
            notes.append("patch sha NOT OPENED on at least one side")
        if transition == "unchanged" and old and new and old.patch_bytes != new.patch_bytes:
            notes.append("same ending, different byte count")
        table_rows.append([letter, describe(old), describe(new), transition,
                           "; ".join(notes) if notes else "-"])
    if table_rows:
        lines.extend(format_table(headers, table_rows))
    else:
        lines.append("  no labeled tasks in either run; nothing to compare")
    if summary:
        parts = [f"{name} {count}" for name, count in summary.items()]
        lines.append("Transition summary: " + "; ".join(parts))
    unknown = before.unknown_key_count + after.unknown_key_count
    if unknown:
        lines.append(
            f"Note: {unknown} unlabeled task row(s) across these runs can't be "
            "matched between runs, so they have no transition row."
        )
    return lines


def format_footer():
    """Markers and NOT OPENED lines that apply to every run."""
    return [
        "Markers and limits:",
        "  Refused-submit marker: the gate.rejections count in each receipt. "
        "Trajectories aren't an input, so no trajectory marker was used.",
        "  Multi-action steps holding a refused submit: NOT OPENED "
        "(trajectories aren't an input; counts aren't printed as zero).",
        "  Cap marker: log_tail matching one of these patterns, with no submit "
        "recorded: " + "; ".join(CAP_PATTERNS),
        "  Junk marker: every added or removed diff line blank or comment-only "
        "for its file type (JS/TS // and /* */ with block state, # files, "
        "shebang counts as real, JSON and other files every non-blank line counts).",
        "  Passes: NOT OPENED. Endings only; no verdict prints before passes are scored.",
        "  A dash means the field is absent or doesn't apply to that task; "
        "NOT OPENED in a note means the readout needed it and couldn't see it.",
    ]


# --- Input handling ----------------------------------------------------------


class InputError(Exception):
    """A user-facing input problem. Messages never echo keys or file paths."""


def load_json_file(path, what):
    """Load a JSON file or raise InputError without echoing path or content."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        raise InputError(f"can't read the {what} file") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise InputError(
            f"the {what} file isn't valid JSON (line {error.lineno}, column {error.colno})"
        ) from None


def parse_patch_specs(specs, run_total):
    """Parse --patch specs into {run_index: {letter: path}}.

    A spec is LETTER=PATH (only with one receipt) or RUN:LETTER=PATH, where
    RUN is the receipt's 1-based position. Letters keep task keys out of the
    command line and out of every message this script prints.
    """
    patches = {}
    for spec in specs:
        head, sep, path = spec.partition("=")
        if not sep or not path:
            raise InputError("a --patch value isn't in LETTER=PATH or RUN:LETTER=PATH form")
        run_index = 1
        letter = head
        if ":" in head:
            run_part, _, letter = head.partition(":")
            if not run_part.isdigit():
                raise InputError("a --patch run number isn't a number")
            run_index = int(run_part)
        elif run_total > 1:
            raise InputError(
                "with more than one receipt, --patch needs RUN:LETTER=PATH "
                "so a patch can't land on the wrong run"
            )
        letter = letter.strip().upper()
        if not valid_letter(letter):
            raise InputError("a --patch letter isn't one of A to F")
        if not 1 <= run_index <= run_total:
            raise InputError("a --patch run number doesn't match a receipt argument")
        per_run = patches.setdefault(run_index, {})
        if letter in per_run:
            raise InputError("two --patch values name the same run and letter")
        per_run[letter] = path
    return patches


def read_patch_files(patch_paths):
    """Read patch files into {letter: (text, note)}. Unreadable isn't fatal."""
    patches = {}
    for letter, path in patch_paths.items():
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
            patches[letter] = (text, None)
        except OSError:
            patches[letter] = (None, "patch file supplied but couldn't be read; patch unjudged")
    return patches


def main(argv=None, out=None):
    """Run the readout. Returns 0 on success, 2 on an input problem."""
    out = out if out is not None else sys.stdout
    parser = argparse.ArgumentParser(
        prog="readout.py",
        description="Print endings, counts, and transitions for canary receipts. "
                    "Tasks print as letters A to F only; keys never print.",
    )
    parser.add_argument("--labels", required=True,
                        help="labels.json mapping task keys to letters A to F")
    parser.add_argument("--patch", action="append", default=[], metavar="SPEC",
                        help="patch file as LETTER=PATH (one receipt) or "
                             "RUN:LETTER=PATH; repeatable")
    parser.add_argument("receipts", nargs="+", help="canary-receipt.json path(s)")
    args = parser.parse_args(argv)

    try:
        labels = load_json_file(args.labels, "labels")
        if not isinstance(labels, dict):
            raise InputError("the labels file isn't a JSON object mapping keys to letters")
        patch_paths = parse_patch_specs(args.patch, len(args.receipts))
        runs = []
        for index, receipt_path in enumerate(args.receipts, start=1):
            receipt = load_json_file(receipt_path, f"receipt {index}")
            if not isinstance(receipt, dict) or not isinstance(receipt.get("tasks"), dict):
                raise InputError(f"receipt {index} has no tasks object; can't read it")
            patches = read_patch_files(patch_paths.get(index, {}))
            runs.append(build_run(index, receipt, labels, patches))
    except InputError as error:
        print(f"readout.py: {error}", file=sys.stderr)
        return 2

    lines = []
    for run in runs:
        if lines:
            lines.append("")
        lines.extend(format_run(run, len(runs)))
    for before, after in zip(runs, runs[1:]):
        lines.append("")
        lines.extend(format_transitions(before, after))
    lines.append("")
    lines.extend(format_footer())
    print("\n".join(lines), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
