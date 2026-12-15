#!/usr/bin/env python3
"""Classify a finished run by its patch and how it ended (v2).

Usage:
    python3 empty_patch_guard.py run.traj.json run.patch

It prints exactly one line to stdout, starting with one of:

    HAS_PATCH           the patch file has non-whitespace in it
                        and the ending isn't one of the two
                        named endings below that keep their own
                        class even with a patch
    CLEAN_SUBMIT_EMPTY  the run submitted, but the patch is empty
    OVERFLOW_EMPTY      the run hit the context limit, patch empty
    OVERFLOW_WITH_PATCH NEW in v2: the run hit the context limit
                        and a non-empty patch still exists
    FORMAT_ERROR_END    NEW in v2: the run ended on repeated
                        format errors, patch or no patch; the
                        patch byte count is always reported
    NO_TOOLCALL_END     the run ended on prose with no tool call,
                        or the harness said the action wasn't
                        executed, and the patch is empty
    MISSING             NEW in v2: the trajectory file doesn't
                        exist at all
    ERROR               the patch is empty and the ending isn't
                        one of the above, or the inputs can't be
                        read or parsed at all

Why v2 exists: doc33 (queue 10) reports real trajectories ending
with info.exit_status values "Submitted",
"ContextWindowExceededError", and "RepeatedFormatError", and it
reports that the old guard called a ContextWindowExceededError
run with an empty patch ERROR, one with a non-empty patch
HAS_PATCH, and a run whose trajectory file was missing entirely
ERROR. Those three shapes now get their own classes, because
lumping them into ERROR or HAS_PATCH hides exactly the counts a
batch summary needs. The real trajectories themselves are NOT
OPENED here; the exit_status strings are taken from doc33 as
reported, and the fixtures in the tests are invented.

Classification by info.exit_status, in order:

1. "ContextWindowExceededError" (matched case-insensitively,
   ignoring separators like "_" and "-") means overflow: an
   empty or whitespace-only patch is OVERFLOW_EMPTY, a
   non-empty patch is OVERFLOW_WITH_PATCH. A patch that
   survives an overflow can still be scored, so it isn't
   OVERFLOW_EMPTY, but the run didn't submit, so it isn't
   plain HAS_PATCH either.
2. "RepeatedFormatError" (same matching) is FORMAT_ERROR_END
   whether the patch is empty or not. Doc33 describes this as
   the no-tool-call path, 3 consecutive format errors, and
   reports one such run still leaving a non-empty patch, so
   the class can't be decided from the patch alone. The
   patch_bytes field says whether there's anything to score.
3. "Submitted", and any other status containing "submit",
   means a clean submit: HAS_PATCH with a non-empty patch,
   CLEAN_SUBMIT_EMPTY without one. Submitted says how the run
   ended, not whether the patch passes anything.
4. Anything else keeps the old behavior. A non-empty patch is
   HAS_PATCH. An empty patch falls back to the modeled-value
   matching the old guard used (overflow phrases and generic
   format or no-tool-call words in the status), then to the
   final messages, then to ERROR. That's deliberate: a
   step-limit or timeout ending with an empty patch isn't any
   of the named failures, and guessing would pollute the
   counts this guard exists to keep honest.

MISSING is about the trajectory file, not the patch file. If
the trajectory path doesn't exist, the class is MISSING and
patch_bytes comes from the patch file when that file can be
read, else 0. A missing patch file with a present trajectory
stays an input ERROR (exit 14), because then the ending is
known but the thing scoring would see can't be checked. In
code, classify(None, patch_text) is the MISSING case, so
callers that already know a trajectory is absent don't have
to fake a trajectory dict.

The patch file is what's judged, not info.submission, because
the patch file is what scoring would see. If the two disagree
on an empty patch, the reason field says so instead of quietly
picking the nicer one.

Exit codes, so a shell script can gate on the class. The old
codes haven't moved; the new classes take the next free codes,
and the numbers aren't a severity ranking:

    0   HAS_PATCH
    10  CLEAN_SUBMIT_EMPTY
    11  OVERFLOW_EMPTY
    12  NO_TOOLCALL_END
    13  ERROR, inputs read fine but the ending isn't recognized
    14  ERROR, an input other than a missing trajectory is
        missing, unreadable, or malformed (the detail goes to
        stderr; stdout still gets one line)
    15  OVERFLOW_WITH_PATCH (non-zero on purpose: the patch may
        be scoreable, but a caller gating on exit 0 shouldn't
        mistake an overflow ending for a clean submit; check
        patch_bytes to decide whether to score it)
    16  FORMAT_ERROR_END (same reasoning; check patch_bytes)
    17  MISSING, the trajectory file doesn't exist

Bad command lines exit 2, which is argparse's usual code.

Trajectory field names (info.exit_status, info.error,
info.submission, messages, extra.actions) follow the queue 7
fixtures, whose README says the shape is modeled and UNTESTED
against a real capture. The three exit_status values above are
reported from real runs in doc33, but no real trajectory was
OPENED for this version, so how those values sit in a real
file is still UNVERIFIED here. A tool_calls field on assistant
messages is also accepted as proof of a tool call, and that's
UNTESTED as well.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EXIT_CODES = {
    "HAS_PATCH": 0,
    "CLEAN_SUBMIT_EMPTY": 10,
    "OVERFLOW_EMPTY": 11,
    "NO_TOOLCALL_END": 12,
    "ERROR": 13,
    "OVERFLOW_WITH_PATCH": 15,
    "FORMAT_ERROR_END": 16,
    "MISSING": 17,
}
INPUT_ERROR_CODE = 14

# The real exit_status values doc33 reports, normalized the same
# way _normalized_status() normalizes a status before comparing.
OVERFLOW_STATUS = "contextwindowexceedederror"
FORMAT_END_STATUS = "repeatedformaterror"

SUBMIT_MARKER = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
NO_TOOLCALL_PHRASE = "action was not executed"
OVERFLOW_PHRASES = (
    "context_overflow",
    "context overflow",
    "context length",
    "context window",
    "maximum context",
    "prompt is too long",
    "prompt too long",
    "too many tokens",
)
NO_TOOLCALL_STATUS_WORDS = (
    "no_toolcall",
    "no tool call",
    "no_tool_call",
    "format_error",
    "format error",
    "formaterror",
)


def message_text(message):
    """Text of one message; content may be a string or parts."""
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                for key in ("text", "content"):
                    if isinstance(part.get(key), str):
                        parts.append(part[key])
                        break
        return "".join(parts)
    return "" if content is None else json.dumps(content)


def messages_of(data):
    """The messages list from a trajectory, or raise ValueError."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError("no messages list found")


def info_of(data):
    if isinstance(data, dict) and isinstance(data.get("info"), dict):
        return data["info"]
    return {}


def _actions(message):
    """Action dicts on an assistant message, [] when there are none."""
    extra = message.get("extra")
    if isinstance(extra, dict) and isinstance(extra.get("actions"), list):
        return [a for a in extra["actions"] if isinstance(a, dict)]
    return []


def _has_tool_call(message):
    if _actions(message):
        return True
    tool_calls = message.get("tool_calls")
    return isinstance(tool_calls, list) and bool(tool_calls)


def _last_assistant(messages):
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "assistant":
            return message
    return None


def _contains_any(text, phrases):
    return any(phrase in text for phrase in phrases)


def _normalized_status(status_text):
    """Lowercase a status and drop separators, for exact matching.

    "ContextWindowExceededError", "context_window_exceeded_error",
    and "context-window-exceeded-error" all normalize to the same
    string, so spelling variants of the real values still match
    while modeled values like "context_overflow" don't sneak into
    the new classes by accident.
    """
    return re.sub(r"[^a-z0-9]", "", status_text.lower())


def classify(data, patch_text):
    """Classify one run. Pure function, no file access.

    data is the parsed trajectory JSON, or None when the
    trajectory file is missing (that's the MISSING class).
    patch_text is the patch file's contents, "" when there's
    no patch to read. Returns a dict with class, exit_status,
    patch_bytes, and reason. Raises ValueError when a present
    trajectory has no messages list.
    """
    patch_bytes = len(patch_text.encode("utf-8", "surrogatepass"))
    has_patch = bool(patch_text.strip())

    if data is None:
        return {"class": "MISSING",
                "exit_status": "unknown",
                "patch_bytes": patch_bytes,
                "reason": "trajectory file is missing, so how "
                          "the run ended can't be checked"}

    messages = messages_of(data)
    info = info_of(data)
    status = info.get("exit_status")
    status_text = status if isinstance(status, str) else ""
    status_low = status_text.lower()
    normalized = _normalized_status(status_text)
    error_text = info.get("error")
    error_low = error_text.lower() if isinstance(error_text, str) else ""

    def result(name, reason):
        return {"class": name,
                "exit_status": status_text or "unknown",
                "patch_bytes": patch_bytes,
                "reason": reason}

    # The two real endings that keep their own class even when a
    # patch exists. These come before the HAS_PATCH shortcut,
    # which is the whole point of v2. RepeatedFormatError is
    # checked on its exact normalized name so a generic modeled
    # "FormatError" still lands in NO_TOOLCALL_END below, the
    # way the old guard classified it.
    if normalized == OVERFLOW_STATUS:
        if has_patch:
            return result("OVERFLOW_WITH_PATCH",
                          "exit_status is "
                          "ContextWindowExceededError and the "
                          "patch file is non-empty, so the patch "
                          "can still be scored but the run "
                          "didn't submit")
        return result("OVERFLOW_EMPTY",
                      "patch file is empty; exit_status is "
                      "ContextWindowExceededError")
    if normalized == FORMAT_END_STATUS:
        if has_patch:
            return result("FORMAT_ERROR_END",
                          "exit_status is RepeatedFormatError "
                          "and the patch file is non-empty, so "
                          "there's a patch to score even though "
                          "the run ended on format errors")
        return result("FORMAT_ERROR_END",
                      "patch file is empty; exit_status is "
                      "RepeatedFormatError")

    if has_patch:
        reason = "patch file is non-empty"
        if status_low and "submit" not in status_low:
            reason += "; ending wasn't a clean submit, check it"
        return result("HAS_PATCH", reason)

    empty_note = "patch file is empty"
    submission = info.get("submission")
    if isinstance(submission, str) and submission.strip():
        empty_note += ("; info.submission is non-empty, so the "
                       "patch capture disagrees with the trajectory")

    # info.exit_status first: it's the harness's own verdict on
    # how the run ended, when it names an ending we know. These
    # substring matches are the old guard's modeled-value
    # handling, kept for statuses that aren't the real values
    # handled above.
    if _contains_any(status_low, OVERFLOW_PHRASES) \
            or "overflow" in status_low:
        return result("OVERFLOW_EMPTY",
                      empty_note + "; exit_status names overflow")
    if _contains_any(status_low, NO_TOOLCALL_STATUS_WORDS):
        return result("NO_TOOLCALL_END",
                      empty_note + "; exit_status names a format "
                      "or no-tool-call ending")
    if "submit" in status_low:
        return result("CLEAN_SUBMIT_EMPTY",
                      empty_note + "; exit_status names a submit")

    # No usable exit_status. Fall back to the final messages.
    last = _last_assistant(messages)
    if last is not None:
        commands = [a.get("command", "") for a in _actions(last)]
        if any(isinstance(c, str) and SUBMIT_MARKER in c
               for c in commands):
            return result("CLEAN_SUBMIT_EMPTY",
                          empty_note + "; last action is the "
                          "submit command")
    tail_text = "\n".join(
        message_text(m).lower() for m in messages[-3:]
        if isinstance(m, dict))
    if _contains_any(error_low, OVERFLOW_PHRASES) \
            or _contains_any(tail_text, OVERFLOW_PHRASES):
        return result("OVERFLOW_EMPTY",
                      empty_note + "; context-length error in "
                      "info.error or the final messages")
    if NO_TOOLCALL_PHRASE in tail_text or NO_TOOLCALL_PHRASE in error_low:
        return result("NO_TOOLCALL_END",
                      empty_note + "; final messages say the "
                      "action wasn't executed")
    if last is not None and messages and messages[-1] is last \
            and not _has_tool_call(last) \
            and message_text(last).strip():
        return result("NO_TOOLCALL_END",
                      empty_note + "; last message is assistant "
                      "prose with no tool call")
    return result("ERROR",
                  empty_note + "; ending isn't a recognized "
                  "submit, overflow, or no-tool-call end")


def format_line(result):
    """One line, safe to grep: class first, then the evidence."""
    status = result["exit_status"].replace("\n", " ").replace("'", "")
    reason = result["reason"].replace("\n", " ")
    return (f"{result['class']} exit_status='{status}' "
            f"patch_bytes={result['patch_bytes']} reason={reason}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Classify a run as HAS_PATCH, "
                    "CLEAN_SUBMIT_EMPTY, OVERFLOW_EMPTY, "
                    "OVERFLOW_WITH_PATCH, FORMAT_ERROR_END, "
                    "NO_TOOLCALL_END, MISSING, or ERROR from "
                    "its trajectory JSON and patch file. Exit "
                    "code follows the class; see the module "
                    "docstring.")
    parser.add_argument("trajectory", help="trajectory JSON file")
    parser.add_argument("patch", help="patch file for the run")
    args = parser.parse_args(argv)

    # A missing trajectory is a class, not an input error. The
    # patch is still read when it exists so patch_bytes is real.
    if not Path(args.trajectory).exists():
        try:
            patch_text = Path(args.patch).read_text(
                encoding="utf-8", errors="surrogatepass")
        except OSError:
            patch_text = ""
        result = classify(None, patch_text)
        print(format_line(result))
        return EXIT_CODES[result["class"]]

    try:
        data = json.loads(
            Path(args.trajectory).read_text(encoding="utf-8"))
        patch_text = Path(args.patch).read_text(
            encoding="utf-8", errors="surrogatepass")
        result = classify(data, patch_text)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        print("ERROR exit_status='unknown' patch_bytes=0 "
              "reason=input missing, unreadable, or malformed; "
              "see stderr")
        return INPUT_ERROR_CODE
    print(format_line(result))
    return EXIT_CODES[result["class"]]


if __name__ == "__main__":
    sys.exit(main())
