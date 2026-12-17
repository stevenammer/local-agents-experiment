"""Plain code baseline for the effort bench. Standard library only.

Written from the label rules and general judgment, as a floor a model
run has to beat. No network, no subprocess, pure functions.
"""

import calendar
import re
from datetime import date, timedelta

_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3,
    "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11,
    "november": 11, "dec": 12, "december": 12,
}
_TIME_WORDS = (
    "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
)
_DAY_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _has(text, *patterns):
    return any(re.search(p, text) for p in patterns)


def bucket(note):
    """Return one of task, idea, worry, errand, appointment."""
    text = (note or "").strip().lower()
    if _has(
        text,
        r"\b(booked|appointment|reservation|scheduled)\b",
        r"\bmeet\b.*\bat\b",
        r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
        r".*\bat\s+(\d|" + _TIME_WORDS + r")\b",
        r"\bat\s+(\d{1,2}(:\d{2})?\s*(am|pm)?|" + _TIME_WORDS + r")\b"
        r".*\b(dentist|doctor|vet|haircut|clinic|tutor|meeting)\b",
        r"\b(dentist|doctor|vet|haircut|clinic)\b.*\bat\s+(\d|"
        + _TIME_WORDS + r")\b",
    ):
        return "appointment"
    if _has(
        text,
        r"\b(worried|worry|anxious|afraid|nervous|scared|concerned)\b",
        r"\bnot sure\b",
        r"\bkeep thinking\b",
        r"\bwhat if .*(fails|breaks|goes wrong|doesn't|does not)\b",
        r"\bmight (be|have|fail|break)\b",
        r"\bhope\b.*\b(doesn't|does not|isn't|is not)\b",
        r"\bsounds? worse\b",
        r"\b(running low|might run out|enough saved)\b",
    ):
        return "worry"
    if _has(
        text,
        r"^\s*what if\b",
        r"\b(idea|imagine|invent)\b",
        r"\bmaybe (we|i) could\b",
        r"\b(a|an) \w+ (game|app|book|story|tool) where\b",
        r"\bcould (turn|become|build|make)\b",
        r"\bsomeday\b.*\b(build|make|write|start)\b",
    ):
        return "idea"
    if _has(
        text,
        r"\b(pick up|drop off|drop .+ at|return .+ to)\b",
        r"\b(buy|grab|get)\b.*\b(store|shop|pharmacy|market|groceries)\b",
        r"\bgo to the (store|pharmacy|post office|market|bank)\b",
        r"\b(groceries|stamps|printer paper)\b.*\b(pick up|buy|get)\b",
        r"^\s*(buy|pick up|drop off)\b",
    ):
        return "errand"
    return "task"


def _next_weekday(today, weekday, strict):
    delta = (weekday - today.weekday()) % 7
    if delta == 0 and strict:
        delta = 7
    return today + timedelta(days=delta)


def due(note, today="2026-12-17"):
    """Return {"task": str, "due": "YYYY-MM-DD" or None}."""
    base = date.fromisoformat(today)
    text = (note or "").strip()
    low = text.lower()
    found = None
    span = None

    def take(match, when):
        nonlocal found, span
        if match and found is None:
            found, span = when, match.span()

    take(re.search(r"\b(?:by |before )?end of (?:the )?month\b", low),
         date(base.year, base.month,
              calendar.monthrange(base.year, base.month)[1]))
    take(re.search(
        r"\b(?:in (?:two|2) weeks?|(?:two|2) weeks? from now)\b", low),
        base + timedelta(days=14))
    take(re.search(r"\bnext week\b", low),
         _next_weekday(base, 0, strict=True))
    take(re.search(r"\btomorrow\b", low), base + timedelta(days=1))
    take(re.search(r"\b(today|tonight)\b", low), base)
    match = re.search(
        r"\bin (\d+|" + "|".join(_DAY_WORDS) + r") days?\b", low)
    if match:
        count = _DAY_WORDS.get(match.group(1))
        if count is None:
            count = int(match.group(1))
        take(match, base + timedelta(days=count))
    match = re.search(r"\bnext (" + "|".join(_WEEKDAYS) + r")\b", low)
    if match:
        take(match, _next_weekday(base, _WEEKDAYS[match.group(1)], True))
    match = re.search(
        r"\b(?:by|on|before) (" + "|".join(_WEEKDAYS) + r")\b", low)
    if match:
        take(match, _next_weekday(base, _WEEKDAYS[match.group(1)], False))
    match = re.search(
        r"\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True))
        + r")\.? (\d{1,2})(?:st|nd|rd|th)?\b", low)
    if match:
        when = date(base.year, _MONTHS[match.group(1)], int(match.group(2)))
        if when < base:
            when = date(base.year + 1, when.month, when.day)
        take(match, when)
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", low)
    if match:
        take(match, date.fromisoformat(match.group(1)))
    match = re.search(r"\b(" + "|".join(_WEEKDAYS) + r")\b", low)
    if match:
        take(match, _next_weekday(base, _WEEKDAYS[match.group(1)], False))

    task = text
    if span:
        task = (text[:span[0]] + " " + text[span[1]:]).strip()
    task = re.sub(r"\s+", " ", task).strip(" ,.;")
    task = re.sub(r"^(please|remind me to)\s+", "", task, flags=re.I)
    return {"task": task, "due": found.isoformat() if found else None}


def notify(message):
    """Return one of now, batch, ignore."""
    text = (message or "").strip().lower()
    if _has(
        text,
        r"\b(save|discount|percent off|% off|sale|coupon|deal|offer)\b",
        r"\b(won a prize|claim your reward|trending|shop now)\b",
        r"\b(unsubscribe|limited time|picked just for you)\b",
        r"\b(new arrivals|flash sale|buy one get)\b",
    ):
        return "ignore"
    if _has(
        text,
        r"\b(urgent|right away|immediately|act now|asap)\b",
        r"\b(today|this afternoon|this morning|tonight)\b",
        r"\bin (an hour|\d+ minutes?|forty minutes|thirty minutes)\b",
        r"\b(suspicious|burst|leak|alarm|overdue|boards|gate just changed)\b",
        r"\b(closing soon|expires today|moved to)\b",
        r"\bconfirm today\b",
    ):
        return "now"
    return "batch"


def summary(email):
    """Return the first sentence, as a floor to beat."""
    text = re.sub(r"\s+", " ", (email or "").strip())
    match = re.search(r"^.*?[.!?](?=\s|$)", text)
    return match.group(0).strip() if match else text


def _summary_extras(body):
    """Date, time, dollar and action phrases found in body, in order."""
    found = []

    def add(match):
        if match:
            phrase = re.sub(r"\s+", " ", match.group(0)).strip(" ,.;")
            if phrase and phrase.lower() not in [f.lower() for f in found]:
                found.append(phrase)

    add(re.search(
        r"\b(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True))
        + r")\.? \d{1,2}(?:st|nd|rd|th)?\b", body, flags=re.I))
    add(re.search(r"\b\d{4}-\d{2}-\d{2}\b", body))
    add(re.search(
        r"\b(?:today|tomorrow|tonight|next week|"
        + "|".join(_WEEKDAYS) + r")\b", body, flags=re.I))
    add(re.search(
        r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b\d{1,2}:\d{2}\b",
        body, flags=re.I))
    add(re.search(r"\$\s?\d[\d,]*(?:\.\d{2})?\b", body))
    for trigger in (r"please send", r"can you", r"due", r"deadline"):
        add(re.search(
            r"\b" + trigger + r"(?:\s+[\w'-]+){0,4}", body, flags=re.I))
    return found


def summary_rules(email_text):
    """One line from code alone: subject or first sentence, plus extras.

    Extras are any date, time, dollar amount or action phrase in the
    body that the base line doesn't already carry. The line stays
    under 25 words and under 140 characters, dropping extras first
    and truncating the base only if it still doesn't fit.
    """
    raw = (email_text or "").strip()
    if not raw:
        return ""
    subject = re.search(r"(?im)^\s*subject:\s*(.+?)\s*$", raw)
    if subject:
        base = re.sub(r"\s+", " ", subject.group(1)).strip()
        body = raw[:subject.start()] + " " + raw[subject.end():]
    else:
        base = summary(raw)
        body = raw[len(base):] if raw.startswith(base) else raw
    body = re.sub(r"\s+", " ", body).strip()

    line = base
    for extra in _summary_extras(body):
        if extra.lower() in line.lower():
            continue
        candidate = line.rstrip(" .;") + "; " + extra
        if len(candidate.split()) < 25 and len(candidate) < 140:
            line = candidate
    words = line.split()
    if len(words) >= 25:
        line = " ".join(words[:24])
    while len(line) >= 140 and " " in line:
        line = line.rsplit(" ", 1)[0].rstrip(" ,.;")
    return line
