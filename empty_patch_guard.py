#!/usr/bin/env python3
"""Classify a finished run by its patch and how it ended.

Usage:
    python3 empty_patch_guard.py run.traj.json run.patch

It prints exactly one line to stdout, starting with one of:

    HAS_PATCH           the patch file has non-whitespace in it
    CLEAN_SUBMIT_EMPTY  the run submitted, but the patch is empty
    OVERFLOW_EMPTY      the run hit the context limit, patch empty
    NO_TOOLCALL_END     the run ended on prose with no tool call,
                        or the harness said the action wasn't
                        executed, and the patch is empty
    ERROR               the patch is empty and the ending isn't
                        one of the above, or the inputs can't be
                        read or parsed at all

The patch file is what's judged, not info.submission, because the
patch file is what scoring would see. If the two disagree, the
reason field says so instead of quietly picking the nicer one. A
non-empty patch is HAS_PATCH whatever the exit status says; the
exit status is still printed so an odd ending isn't hidden.

For an empty patch, info.exit_status decides first when it names
a known ending. Only when it doesn't (missing, or a value this
tool doesn't recognize) do the final messages get a say: a submit
command in the last assistant action, a context-length error in
info.error or the last few messages, the phrase "action was not
executed", or a last assistant message with prose and no actions.
Anything else is ERROR. That's deliberate: a step-limit or timeout
ending with an empty patch isn't any of the three named failures,
and guessing would pollute the counts this guard exists to keep
honest.

Exit codes, so a shell script can gate on the class:

    0   HAS_PATCH
    10  CLEAN_SUBMIT_EMPTY
    11  OVERFLOW_EMPTY
    12  NO_TOOLCALL_END
    13  ERROR, inputs read fine but the ending isn't recognized
    14  ERROR, an input is missing, unreadable, or malformed
        (the detail goes to stderr; stdout still gets one line)

Bad command lines exit 2, which is argparse's usual code.

Trajectory field names (info.exit_status, info.error,
info.submission, messages, extra.actions) follow the queue 7
fixtures, whose README says the shape is modeled and UNTESTED
against a real capture. The exit_status values in those fixtures
are modeled too ("submitted (modeled value)" and friends), so
this tool matches substrings like "submit", "overflow", and
"format" rather than exact values. Real exit_status values are
UNTESTED here; if a real one doesn't match, the run lands in
ERROR with the value printed, which is the safe failure. A
tool_calls field on assistant messages is also accepted as proof
of a tool call, and that's UNTESTED as well.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

EXIT_CODES = {
    "HAS_PATCH": 0,
    "CLEAN_SUBMIT_EMPTY": 10,
    "OVERFLOW_EMPTY": 11,
    "NO_TOOLCALL_END": 12,
    "ERROR": 13,
}
INPUT_ERROR_CODE = 14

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


def classify(data, patch_text):
    """Classify one run. Pure function, no file access.

    data is the parsed trajectory JSON, patch_text is the patch
    file's contents. Returns a dict with class, exit_status,
    patch_bytes, and reason. Raises ValueError when the
    trajectory has no messages list.
    """
    messages = messages_of(data)
    info = info_of(data)
    status = info.get("exit_status")
    status_text = status if isinstance(status, str) else ""
    status_low = status_text.lower()
    error_text = info.get("error")
    error_low = error_text.lower() if isinstance(error_text, str) else ""
    patch_bytes = len(patch_text.encode("utf-8", "surrogatepass"))

    def result(name, reason):
        return {"class": name,
                "exit_status": status_text or "unknown",
                "patch_bytes": patch_bytes,
                "reason": reason}

    if patch_text.strip():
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
    # how the run ended, when it names an ending we know.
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
                    "NO_TOOLCALL_END, or ERROR from its "
                    "trajectory JSON and patch file. Exit code "
                    "follows the class; see the module docstring.")
    parser.add_argument("trajectory", help="trajectory JSON file")
    parser.add_argument("patch", help="patch file for the run")
    args = parser.parse_args(argv)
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
