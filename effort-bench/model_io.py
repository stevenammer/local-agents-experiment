"""Prompt building and answer parsing for a small local model.

Pure Python, standard library only, no network, no subprocess, no model
calls. build_prompt(job, text) returns one short prompt string per job.
parse_answer(job, raw) turns messy raw model output into the answer
shape effort_bench.score takes:

- bucket:  one label string (task, errand, appointment, idea, worry,
  reference)
- notify:  one label string (now, batch, ignore)
- due:     {"task": str, "due": "YYYY-MM-DD" or None}
- summary: one line of text under 140 characters

parse_answer returns None when nothing usable is found. Unknown jobs
raise ValueError, same as effort_bench.score.
"""

import json
import re
from datetime import datetime

JOBS = ("bucket", "due", "notify", "summary")
BUCKET_LABELS = ("task", "errand", "appointment", "idea", "worry",
                 "reference")
NOTIFY_LABELS = ("now", "batch", "ignore")
_LABELS = {"bucket": BUCKET_LABELS, "notify": NOTIFY_LABELS}

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S | re.I)
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DUE_FIELD_RE = re.compile(r'"due"\s*:\s*"?([^",}]+)"?', re.I)
_TASK_FIELD_RE = re.compile(r'"task"\s*:\s*"([^"]*)"', re.I)


def _check_job(job):
    if job not in JOBS:
        raise ValueError("unknown job: %r" % (job,))


def build_prompt(job, text, today="2026-12-17"):
    """Return one prompt string for job, under 120 words for a short note."""
    _check_job(job)
    note = (text or "").strip()
    if job == "bucket":
        return (
            "Sort this note into exactly one bucket: task, errand, "
            "appointment, idea, worry, reference.\n"
            "Reply with only the bucket word.\n"
            "Note: " + note
        )
    if job == "notify":
        return (
            "How urgent is this note? Pick exactly one level: now, "
            "batch, ignore.\n"
            "Reply with only the level word.\n"
            "Note: " + note
        )
    if job == "due":
        return (
            "Today is " + today + ". Read this note and reply with only "
            'JSON like {"task": "short task name", "due": "YYYY-MM-DD"}. '
            'Use "due": null when the note has no due date.\n'
            "Note: " + note
        )
    return (
        "Summarize this note in one line under 140 characters. "
        "Keep the key names, dates and amounts. Reply with only the "
        "summary line.\n"
        "Note: " + note
    )


def _unfence(raw):
    match = _FENCE_RE.search(raw)
    return match.group(1) if match else raw


def _parse_label(job, raw):
    lowered = raw.lower()
    best = None
    for label in _LABELS[job]:
        match = re.search(r"\b" + re.escape(label) + r"\b", lowered)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), label)
    return best[1] if best else None


def _clean_due(value):
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    text = value.strip().strip(".").lower()
    if text in ("", "none", "null", "no date", "n/a"):
        return None
    match = _DATE_RE.search(text)
    if not match:
        return None
    candidate = match.group(0)
    try:
        datetime.strptime(candidate, "%Y-%m-%d")
    except ValueError:
        return None
    return candidate


def _parse_due(raw):
    body = _unfence(raw)
    task = None
    due = None
    found = False
    start = body.find("{")
    end = body.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(body[start:end + 1])
        except ValueError:
            data = None
        if isinstance(data, dict) and ("task" in data or "due" in data):
            found = True
            if isinstance(data.get("task"), str):
                task = data["task"].strip()
            due = _clean_due(data.get("due"))
    if not found:
        task_match = _TASK_FIELD_RE.search(body)
        due_match = _DUE_FIELD_RE.search(body)
        if task_match:
            found = True
            task = task_match.group(1).strip()
        if due_match:
            found = True
            due = _clean_due(due_match.group(1))
    if not found:
        date_match = _DATE_RE.search(body)
        if date_match and _clean_due(date_match.group(0)):
            return {"task": "", "due": _clean_due(date_match.group(0))}
        return None
    return {"task": task or "", "due": due}


def _parse_summary(raw):
    body = _unfence(raw)
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines:
        return None
    text = " ".join(lines)
    text = re.sub(r"\s+", " ", text).strip().strip('"').strip()
    if not text:
        return None
    if len(text) < 140:
        return text
    cut = text[:139]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:") or None


def parse_answer(job, raw):
    """Turn raw model output into an effort_bench answer, or None."""
    _check_job(job)
    if not isinstance(raw, str) or not raw.strip():
        return None
    if job in _LABELS:
        return _parse_label(job, raw)
    if job == "due":
        return _parse_due(raw)
    return _parse_summary(raw)
