"""Scorer for effort bench answers. Python 3 stdlib only.

score(kind, key_items, answers) grades answers in the same order as
key_items. Missing answers (a shorter list) score wrong. Extra answers
are ignored. Unknown kinds raise ValueError.
"""

import re

_KINDS = ("bucket", "notify", "due", "summary")
_WORD_RE = re.compile(r"[a-z0-9]+")


def _norm_text(value):
    return value.strip().lower() if isinstance(value, str) else None


def _words(text):
    if not isinstance(text, str):
        return []
    return _WORD_RE.findall(text.lower())


def _score_exact(key_value, answer):
    got = _norm_text(answer)
    if got is None:
        return False, 0.0, "answer isn't a string"
    want = _norm_text(key_value)
    if got == want:
        return True, 1.0, "exact match"
    return False, 0.0, "got %r, want %r" % (answer, key_value)


def _norm_due(value):
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return value


def _score_due(item, answer):
    if not isinstance(answer, dict):
        return False, 0.0, "answer isn't a dict"
    want_due = _norm_due(item.get("due"))
    got_due = _norm_due(answer.get("due"))
    if got_due != want_due:
        return False, 0.0, "due %r doesn't match %r" % (got_due, want_due)
    key_words = _words(item.get("task", ""))
    if not key_words:
        return True, 1.0, "due matches, no key words to check"
    answer_words = set(_words(answer.get("task", "")))
    hits = sum(1 for word in key_words if word in answer_words)
    share = hits / len(key_words)
    if share >= 0.5:
        return True, 1.0, "due matches, %d/%d task words present" % (
            hits, len(key_words))
    return False, 0.0, "due matches but only %d/%d task words present" % (
        hits, len(key_words))


def _score_summary(item, answer):
    if not isinstance(answer, str):
        return False, 0.0, "answer isn't a string"
    if "\n" in answer or "\r" in answer:
        return False, 0.0, "answer isn't one line"
    if len(answer) >= 140:
        return False, 0.0, "answer isn't under 140 characters"
    keywords = item.get("keywords") or []
    if not keywords:
        return True, 1.0, "no keywords to check"
    lowered = answer.lower()
    hits = sum(1 for kw in keywords
               if isinstance(kw, str) and kw.lower() in lowered)
    share = hits / len(keywords)
    correct = share == 1.0
    return correct, share, "%d/%d keywords present" % (hits, len(keywords))


def _score_item(kind, item, answer, missing):
    if missing:
        return False, 0.0, "missing answer"
    if kind == "bucket":
        return _score_exact(item.get("bucket"), answer)
    if kind == "notify":
        return _score_exact(item.get("level"), answer)
    if kind == "due":
        return _score_due(item, answer)
    return _score_summary(item, answer)


def score(kind, key_items, answers):
    """Grade answers against key_items for one kind.

    Answers line up with key_items by position. A shorter answers list
    leaves the rest missing (scored wrong); extra answers are ignored.
    Returns a dict with per-item results plus correct, count, points
    (sum of per-item scores) and a "correct/count" total string.
    """
    if kind not in _KINDS:
        raise ValueError("unknown kind: %r" % (kind,))
    key_items = list(key_items or [])
    answers = list(answers or [])
    results = []
    for index, item in enumerate(key_items):
        missing = index >= len(answers)
        answer = None if missing else answers[index]
        correct, points, detail = _score_item(kind, item or {}, answer, missing)
        results.append({"index": index, "correct": correct,
                        "score": points, "detail": detail})
    correct_count = sum(1 for r in results if r["correct"])
    return {
        "kind": kind,
        "results": results,
        "correct": correct_count,
        "count": len(key_items),
        "points": sum(r["score"] for r in results),
        "total": "%d/%d" % (correct_count, len(key_items)),
    }


def report(results_by_kind):
    """Return a short plain-text table, one row per kind plus overall."""
    if not results_by_kind:
        return "No results."
    lines = ["kind      total   points"]
    total_correct = 0
    total_count = 0
    total_points = 0.0
    for kind in sorted(results_by_kind):
        result = results_by_kind[kind] or {}
        total = result.get("total", "0/0")
        points = float(result.get("points", 0.0))
        lines.append("%-9s %-7s %.2f" % (kind, total, points))
        total_correct += int(result.get("correct", 0))
        total_count += int(result.get("count", 0))
        total_points += points
    lines.append("%-9s %d/%-5d %.2f" % (
        "overall", total_correct, total_count, total_points))
    return "\n".join(lines)
