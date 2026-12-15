#!/usr/bin/env python3
"""Where the minutes went in a Kaggle canary receipt.

Usage:
    python3 batch_timeline.py canary-receipt.json
    python3 batch_timeline.py canary-receipt.json --json

It reads the receipt's timed steps and prints a table of
minutes and fraction of the total for each bucket: build,
download, server load, speed test, batch, and other. Steps
that don't match a bucket land in other and are named in the
report, so the fractions always add up and nothing is quietly
dropped or forced into a bucket it doesn't belong in.

Assumed receipt shape, stated plainly because a real receipt
is NOT OPENED here and this shape is UNTESTED against one.
The job text says the receipt has steps with `sec`, and
validate_receipt.py (queue 5) already guessed a receipt with
a "steps" field that may be a list. Building on that, this
tool handles:

- {"steps": [{"name": "build", "sec": 600}, ...]} and the
  same list under "timeline", "phases", or "stages", or as a
  bare top-level list of step objects.
- A step's label under "name", "step", "label", or "phase".
- A step's seconds under "sec", "secs", "seconds",
  "elapsed_sec", "duration_sec", or "time_sec"; or minutes
  under "minutes" / "min", converted to seconds.
- "steps" as an object mapping label to seconds, or label to
  a step object with a seconds field.

Anything else is an error, not a guess: no timed steps found
exits 2. Tighten this once a real receipt is in hand.

Bucket matching is keyword based on the step label, checked
in this order so the specific beats the generic: speed test
(speed, tok/s, tokens per second, throughput, benchmark),
server load (server, load, health, ready, warmup), download
(download, fetch, pull, wget, curl, hf, weights, prebuilt),
build (build, compile, cmake, make), batch (batch, task,
eval, agent, screening, run). Keywords match on word
boundaries, so "download" doesn't trip the "load" keyword.
The order has teeth: "download
prebuilt" is download, not build, and "server speed test" is
speed test, not server load. A label like "setup" or "queue"
matches nothing and goes to other, which is the honest answer
until real labels are seen. Keyword matching on invented
labels is UNTESTED; real step names may need new keywords.

Fractions are of the summed step seconds. If the receipt also
carries a total that doesn't match the sum, that gap isn't
shown, because which total field is real isn't known yet.

Step labels are truncated to 80 chars in the report, with
control characters escaped so a label can't forge extra report
lines. No task text is printed; per-task rows aren't read at
all. Underscores and hyphens in labels count as spaces for
bucket matching, so "server_load" and "warm-up" bucket the same
as their spaced forms. A duration field that's present but
unusable (text, negative, NaN), or two duration fields that
disagree, is an error rather than a silent fallback to another
field. Two step-list keys that disagree, and duplicate keys in
the JSON file, are errors too. Totals that overflow float range
are an error, not inf or nan in the report.

Exit codes: 0 = table printed
Exit codes: 2 = bad input (unreadable file, no timed steps found, a step with no usable seconds)

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

BUCKETS = ("build", "download", "server load", "speed test",
           "batch", "other")
# Checked in order: specific buckets before generic ones, so
# "server speed test" isn't server load and "download
# prebuilt" isn't build. "other" has no keywords by design.
# Word-boundary patterns, not substrings: "download" contains
# "load", and a substring match would bucket every download
# as server load.
KEYWORDS = (
    ("speed test", r"speed|tok/s|tokens per second|throughput"
                   r"|benchmark"),
    ("server load", r"server|load|loading|health|ready"
                    r"|warmup|warm up"),
    ("download", r"download|fetch|pull|wget|curl|hf|weights"
                 r"|prebuilt"),
    ("build", r"build|compile|cmake|make"),
    ("batch", r"batch|tasks?|eval|agent|screening|run"),
)
KEYWORD_RES = tuple(
    (bucket, re.compile(r"\b(?:" + pattern + r")\b"))
    for bucket, pattern in KEYWORDS)
STEP_LIST_KEYS = ("steps", "timeline", "phases", "stages")
LABEL_KEYS = ("name", "step", "label", "phase")
SECOND_KEYS = ("sec", "secs", "seconds", "elapsed_sec",
               "duration_sec", "time_sec")
MINUTE_KEYS = ("minutes", "min")


def _number(value):
    if isinstance(value, (int, float)) \
            and not isinstance(value, bool) \
            and math.isfinite(value) and value >= 0:
        return float(value)
    return None


def _step_seconds(step, label):
    """Seconds for one step, or raise on corrupt duration fields.

    A field that's present and not null has to be usable, and
    every present field has to agree. The old code took the
    first usable field, so {"sec": -5, "minutes": 2} silently
    reported 120 seconds and hid a corrupt receipt.
    """
    found = []
    for key, scale in ([(key, 1.0) for key in SECOND_KEYS]
                       + [(key, 60.0) for key in MINUTE_KEYS]):
        if key not in step or step[key] is None:
            continue
        value = _number(step[key])
        if value is None:
            raise ValueError(
                f"step '{label[:80]}' has an unusable {key} "
                f"value {step[key]!r}; durations have to be "
                "finite numbers at or above zero")
        seconds = value * scale
        if not math.isfinite(seconds):
            raise ValueError(
                f"step '{label[:80]}' duration overflows float "
                "range, so it can't be reported honestly")
        found.append((key, seconds))
    if not found:
        return None
    first_key, first = found[0]
    for key, seconds in found[1:]:
        if not math.isclose(seconds, first, rel_tol=1e-9,
                            abs_tol=1e-9):
            raise ValueError(
                f"step '{label[:80]}' has disagreeing duration "
                f"fields: {first_key} says {first} seconds and "
                f"{key} says {seconds} seconds")
    return first


def _clean_label(label):
    """Label safe to print on one report line."""
    cleaned = "".join(
        char if char.isprintable() else f"\\x{ord(char):02x}"
        for char in label)
    return cleaned[:80]


def steps_of(data):
    """[(label, seconds), ...] from a receipt, or raise."""
    raw = None
    if isinstance(data, list):
        raw = data
    elif isinstance(data, dict):
        present = [key for key in STEP_LIST_KEYS if key in data]
        usable = [key for key in present
                  if isinstance(data[key], (list, dict))]
        bad = [key for key in present
               if data[key] is not None
               and not isinstance(data[key], (list, dict))]
        if bad:
            raise ValueError(
                f"{bad[0]!r} isn't a list or object of "
                "steps, so its timed steps can't be read")
        if len(usable) > 1 and any(
                data[key] != data[usable[0]] for key in usable[1:]):
            raise ValueError(
                "the receipt carries disagreeing step lists "
                f"under {', '.join(usable)}, so which one is "
                "real can't be guessed")
        if usable:
            raw = data[usable[0]]
    if raw is None:
        raise ValueError(
            "can't find timed steps: expected a steps (or "
            "timeline, phases, stages) list of objects with a "
            "name and sec, a steps object mapping name to sec, "
            "or a top-level list of step objects")
    if isinstance(raw, dict):
        # The mapping key is the label. It wins over any name
        # inside the value, which used to silently rebucket the
        # step under a different label.
        raw = [{**(value if isinstance(value, dict)
                   else {"sec": value}),
                "name": label if isinstance(label, str)
                else str(label)}
               for label, value in raw.items()]
    steps = []
    for index, step in enumerate(raw):
        if not isinstance(step, dict):
            raise ValueError(
                f"step {index} isn't an object, so its seconds "
                "can't be read")
        label = next((step[key] for key in LABEL_KEYS
                      if isinstance(step.get(key), str)
                      and step[key].strip()), None)
        if label is None:
            label = f"step {index + 1}"
        label = label.strip()
        seconds = _step_seconds(step, label)
        if seconds is None:
            raise ValueError(
                f"step '{_clean_label(label)}' has no usable seconds "
                "field (looked for "
                + ", ".join(SECOND_KEYS + MINUTE_KEYS) + ")")
        steps.append((label, seconds))
    if not steps:
        raise ValueError("the steps list is empty, so there's "
                         "no timeline to report")
    return steps


def bucket_of(label):
    if not isinstance(label, str):
        return "other"
    # Labels in receipts are often snake_case or hyphenated.
    # Word boundaries don't fire next to "_" (it's a word
    # character), so "server_load" used to land in other.
    lowered = re.sub(r"[_\-]+", " ", label.lower())
    lowered = lowered.replace("\u200b", "").replace("\ufeff", "")
    for bucket, pattern in KEYWORD_RES:
        if pattern.search(lowered):
            return bucket
    return "other"


def timeline(data):
    """Bucket minutes and fractions, plus the step listing."""
    steps = steps_of(data)
    seconds = {bucket: 0.0 for bucket in BUCKETS}
    listing = []
    for label, secs in steps:
        bucket = bucket_of(label)
        seconds[bucket] += secs
        listing.append({"label": _clean_label(label),
                        "bucket": bucket,
                        "seconds": secs,
                        "minutes": round(secs / 60.0, 3)})
    total = sum(seconds.values())
    if not math.isfinite(total):
        raise ValueError(
            "the step seconds add up past float range, so "
            "fractions can't be reported honestly")
    buckets = [{
        "bucket": bucket,
        "seconds": seconds[bucket],
        "minutes": round(seconds[bucket] / 60.0, 3),
        "fraction": (seconds[bucket] / total) if total else 0.0,
    } for bucket in BUCKETS]
    return {"total_seconds": total,
            "total_minutes": round(total / 60.0, 3),
            "buckets": buckets,
            "steps": listing}


def format_report(result):
    lines = ["bucket        minutes  fraction",
             "------------  -------  --------"]
    for row in result["buckets"]:
        lines.append(f"{row['bucket']:<14}"
                     f"{row['minutes']:>7.1f}  "
                     f"{row['fraction']:>7.1%}")
    lines.append(f"{'total':<14}"
                 f"{result['total_minutes']:>7.1f}  "
                 f"{1.0 if result['total_seconds'] else 0.0:>7.1%}")
    lines.append("steps:")
    for step in result["steps"]:
        lines.append(f"  {step['label']}: "
                     f"{step['minutes']:.1f} min "
                     f"({step['bucket']})")
    other = [step["label"] for step in result["steps"]
             if step["bucket"] == "other"]
    if other:
        lines.append("note: these steps matched no bucket and "
                     "count as other: " + ", ".join(other))
    return "\n".join(lines) + "\n"


def _no_duplicate_keys(pairs):
    """json object hook: duplicate keys are corrupt input.

    Plain json.loads keeps the last value and drops the rest,
    so {"sec": 60, "sec": 9999} would report one of them with
    no hint the other existed.
    """
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(
                f"duplicate key {key!r} in the receipt JSON")
        obj[key] = value
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Table of where the minutes went in a "
                    "canary receipt: build, download, server "
                    "load, speed test, batch, other.")
    parser.add_argument("receipt", help="canary receipt JSON file")
    parser.add_argument("--json", action="store_true",
                        help="print the report as JSON")
    args = parser.parse_args(argv)
    try:
        data = json.loads(
            Path(args.receipt).read_text(encoding="utf-8-sig"),
            object_pairs_hook=_no_duplicate_keys)
        result = timeline(data)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
