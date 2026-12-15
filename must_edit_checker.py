#!/usr/bin/env python3
"""Must-edit readout per trajectory: stat shown, stat, patch.

Usage:
    python3 must_edit_checker.py run1.traj.json run2.traj.json
    python3 must_edit_checker.py run1.traj.json --json
    python3 must_edit_checker.py run1.traj.json --show-paths

One verdict line per trajectory, labeled traj1, traj2, ... in
input order. File names, task text, and commands are never
printed. File paths from the stat output and the patch are
counted but not printed unless --show-paths is given, because a
path can carry more than a reader needs. Three questions, each
answered yes, no, or unknown, never a guessed no:

1. diff_stat_before_submit: did a `git diff --stat` command run
   before the submit? A command counts when it sits in a step
   before the submit step, or in the submit step itself with the
   submit sentinel after it in the same command or a later
   command of the same step, which proves the order. A diff stat
   in the submit step with no provable order doesn't count, and
   the line says so. If no submit is found at all, this is
   unknown (there is no "before submit" to check against), and
   diff_stat_seen_anywhere still reports what was seen. If the
   only submit evidence is info.exit_status, the step can't be
   pinned, so any diff stat in the trajectory counts and the
   evidence label says info_only.
2. last_stat_non_test: did the last such stat output before
   submit list a non-test file? The last one governs, because it
   is the state closest to submit; any_stat_non_test is reported
   too so an earlier good stat isn't hidden. An empty observation
   means the stat listed nothing, so the answer is no. A missing
   observation, or output with no parseable stat lines (an error
   message, a truncated capture), means unknown. A summary line
   with no file lines is unknown too, since the file lines may
   have been cut.
3. patch_non_test: did the final patch touch a non-test file?
   The patch source, in order: info.model_patch, info.patch, a
   top-level model_patch or patch field (an empty string there
   is an empty patch, so the answer is no), else the diff text
   after the sentinel line in the submit observation. With no
   patch source at all the answer is unknown; this tool doesn't
   infer the final patch from the last git diff it saw, because
   that diff may not be what got submitted. A non-empty patch
   with no parseable file headers is unknown, not no.

Test-file classification is a path heuristic, UNTESTED against a
real capture: a path segment named test, tests, testing,
__tests__, spec, or specs, or a basename matching test_*, *_test.*,
*.test.*, *_spec.*, *Test.* (capital T), or conftest.py. Anything
else counts as non-test, including docs and config, so a patch
that only edits a README reads as patch_non_test=yes; the counts
are printed so that call stays visible.

Assumed trajectory shape, same as submit_flow_probe.py: a JSON
object with a "messages" list (or "trajectory" / "history", or a
bare list), assistant commands under extra.actions[].command
(tool_calls and fenced bash blocks also handled, UNTESTED), an
optional "info" object with "exit_status", and observations as
the following user/tool messages, possibly JSON with "output"
and "returncode". A step is one assistant message, numbered
from 1. Real trajectories are NOT OPENED here. A command that
merely mentions git diff --stat inside quotes or a heredoc
would still match the pattern, so a yes here is pattern
evidence, not proof the command ran. Submit detection
follows submit_flow_probe.py: sentinel observation first, then
an exit message, then a sentinel command that no observation
proved failed, then info.exit_status alone.

The verdict token summarizes, the fields decide:
must_edit_ok (last stat and patch both show a non-test file),
patch_test_only_or_empty, patch_non_test_stat_missing (patch is
fine but no stat before submit listed a non-test file),
patch_non_test_stat_unknown, unknown_patch. A summary line
counts tokens across trajectories.

Exit codes: 0 = every trajectory is must_edit_ok,
1 = at least one trajectory is not must_edit_ok (including
unknowns), 2 = bad input (unreadable or malformed file; verdict
lines for the readable files are still printed).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SENTINEL = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
TEST_SEGMENTS = {"test", "tests", "testing", "__tests__",
                 "spec", "specs"}
TEST_BASENAME = re.compile(
    r"^(test_.+|.+_test\..+|.+\.test\..+|.+_spec\..+"
    r"|.+Test\..+|conftest\.py)$")
DIFF_STAT_RE = re.compile(
    r"\bgit\b(?:\s+-C\s+\S+|\s+-\S+)*\s+diff\b[^|;&\n]*--stat\b")
STAT_LINE_RE = re.compile(
    r"^\s*(.+?)\s*\|\s*(?:\d+(?:\s.*)?|Bin\b.*)$")
STAT_SUMMARY_RE = re.compile(
    r"^\s*\d+ files? changed\b")
PATCH_HEADER_RE = re.compile(r"^diff --git\s+(.+)$", re.MULTILINE)


def messages_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a messages list: expected a JSON object "
        "with a messages (or trajectory, or history) list, or "
        "a top-level list of messages")


def message_text(message):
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


def commands_of(message):
    """Command strings on one assistant message, [] if none."""
    commands = []
    extra = message.get("extra")
    if isinstance(extra, dict) and isinstance(extra.get("actions"), list):
        for action in extra["actions"]:
            if isinstance(action, dict):
                for key in ("command", "cmd"):
                    if isinstance(action.get(key), str):
                        commands.append(action[key])
                        break
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list):
        for call in tool_calls:
            if not isinstance(call, dict):
                continue
            if isinstance(call.get("command"), str):
                commands.append(call["command"])
                continue
            function = call.get("function")
            arguments = function.get("arguments") \
                if isinstance(function, dict) else None
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = None
            if isinstance(arguments, dict) \
                    and isinstance(arguments.get("command"), str):
                commands.append(arguments["command"])
    if not commands:
        for block in re.findall(
                r"```(?:bash|sh|shell)?\s*\n(.*?)```",
                message_text(message), re.DOTALL):
            if block.strip():
                commands.append(block.strip())
    return commands


def unwrap_observation(text):
    """(output, returncode) from an observation message text."""
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict) \
            and isinstance(parsed.get("output"), str):
        return parsed["output"], parsed.get("returncode")
    return text, None


def is_test_path(path):
    parts = [part for part in path.replace("\\", "/").split("/")
             if part not in ("", ".")]
    if not parts:
        return False
    if any(part in TEST_SEGMENTS for part in parts[:-1]):
        return True
    return bool(TEST_BASENAME.match(parts[-1]))


def _stat_paths(output):
    """Paths from git diff --stat output, or None if unparseable.

    An empty output is a definite empty list. Non-empty output
    with no file lines is None: it might be an error message or
    a truncated capture, and either way it doesn't prove the
    stat listed nothing.
    """
    paths = []
    for line in output.splitlines():
        if STAT_SUMMARY_RE.match(line):
            continue
        match = STAT_LINE_RE.match(line)
        if not match:
            continue
        raw = match.group(1).strip().strip('"')
        paths.extend(_expand_rename(raw))
    if paths:
        return paths
    if not output.strip():
        return []
    return None


def _expand_rename(raw):
    """Both sides of a stat rename, braces expanded if present."""
    if "=>" not in raw:
        return [raw]
    brace = re.match(r"^(.*)\{(.+?)\s*=>\s*(.+?)\}(.*)$", raw)
    if brace:
        prefix, old, new, suffix = brace.groups()
        return [prefix + old.strip() + suffix,
                prefix + new.strip() + suffix]
    old, _arrow, new = raw.partition("=>")
    return [old.strip(), new.strip()]


def _patch_paths(patch):
    """Paths a patch touches, or None if it can't be parsed.

    An empty patch is a definite empty list. Headers are
    `diff --git a/x b/y`, with ---/+++ lines as a fallback.
    /dev/null sides (new or deleted files) don't count.
    """
    if not patch.strip():
        return []
    paths = []
    for header in PATCH_HEADER_RE.findall(patch):
        sides = header.strip().strip('"').split()
        for side in sides:
            side = side.strip('"')
            if side.startswith(("a/", "b/")):
                side = side[2:]
            if side and side != "/dev/null":
                paths.append(side)
    if not paths:
        for line in patch.splitlines():
            if line.startswith(("--- ", "+++ ")):
                side = line[4:].strip().split("\t")[0].strip('"')
                if side.startswith(("a/", "b/")):
                    side = side[2:]
                if side and side != "/dev/null":
                    paths.append(side)
    if not paths:
        return None
    return sorted(set(paths))


def _non_test(paths):
    """yes/no/unknown for a path list that may be None."""
    if paths is None:
        return "unknown"
    return "yes" if any(not is_test_path(p) for p in paths) \
        else "no"


def _parse_steps(messages):
    """Steps with commands and observations, plus submit facts."""
    steps = []
    submit_step = None
    source = None
    sentinel_command_steps = []
    failed_steps = set()
    sentinel_output = None
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "assistant":
            commands = commands_of(message)
            steps.append({"commands": commands,
                          "observations": []})
            if any(SENTINEL in command for command in commands):
                sentinel_command_steps.append(len(steps))
            continue
        extra = message.get("extra")
        if isinstance(extra, dict) \
                and extra.get("exit_status") == "Submitted" \
                and submit_step is None and steps:
            submit_step, source = len(steps), "exit_message"
            continue
        if role in OBSERVATION_ROLES and steps:
            output, returncode = unwrap_observation(
                message_text(message))
            steps[-1]["observations"].append(output)
            lines = output.lstrip().splitlines()
            if lines and lines[0].strip() == SENTINEL:
                if isinstance(returncode, int) and returncode != 0:
                    failed_steps.add(len(steps))
                elif submit_step is None:
                    submit_step, source = len(steps), \
                        "sentinel_output"
                    sentinel_output = output
    if submit_step is None:
        live = [step for step in sentinel_command_steps
                if step not in failed_steps]
        if live:
            submit_step, source = live[-1], "sentinel_command"
    return steps, submit_step, source, sentinel_output


def _stat_events(steps, submit_step, source):
    """Diff stat events before submit, plus anywhere counts."""
    before = []
    seen_anywhere = 0
    same_step_unordered = 0
    for step_index, step in enumerate(steps, start=1):
        for command_index, command in enumerate(step["commands"]):
            for match in DIFF_STAT_RE.finditer(command):
                seen_anywhere += 1
                if submit_step is None:
                    continue
                if step_index < submit_step or source == "info_only":
                    counts = True
                elif step_index == submit_step:
                    later = step["commands"][command_index + 1:]
                    counts = SENTINEL in command[match.end():] \
                        or any(SENTINEL in c for c in later)
                    if not counts:
                        same_step_unordered += 1
                else:
                    counts = False
                if counts:
                    observation = "\n".join(step["observations"]) \
                        if step["observations"] else None
                    paths = _stat_paths(observation) \
                        if observation is not None else None
                    before.append({
                        "step": step_index,
                        "paths": paths,
                        "non_test": _non_test(paths),
                        "combined_observation":
                            len(step["commands"]) > 1,
                    })
    return before, seen_anywhere, same_step_unordered


def _final_patch(data, sentinel_output):
    """(paths or None, source, empty flag) for the final patch."""
    info = data.get("info") if isinstance(data, dict) else None
    candidates = []
    if isinstance(info, dict):
        candidates += [("info.model_patch", info.get("model_patch")),
                       ("info.patch", info.get("patch"))]
    if isinstance(data, dict):
        candidates += [("model_patch", data.get("model_patch")),
                       ("patch", data.get("patch"))]
    for name, value in candidates:
        if value is None:
            continue
        if not isinstance(value, str):
            return None, name + " (not text)", False
        return _patch_paths(value), name, not value.strip()
    if sentinel_output is not None:
        _first, _sep, rest = sentinel_output.lstrip() \
            .partition("\n")
        return _patch_paths(rest), "sentinel_output", \
            not rest.strip()
    return None, "none", False


def check(data):
    """The verdict dict for one trajectory."""
    messages = messages_of(data)
    steps, submit_step, source, sentinel_output = \
        _parse_steps(messages)
    info = data.get("info") if isinstance(data, dict) else None
    exit_status = info.get("exit_status") \
        if isinstance(info, dict) else None
    if not isinstance(exit_status, str):
        exit_status = None
    submitted = submit_step is not None
    if not submitted and exit_status \
            and "submit" in exit_status.lower():
        submitted, source = True, "info_only"
        # Step unknown; _stat_events treats info_only as before.
        submit_step_for_stats = len(steps) + 1
    else:
        submit_step_for_stats = submit_step
    events, seen_anywhere, unordered = _stat_events(
        steps, submit_step_for_stats, source)

    if not submitted:
        shown = "unknown"
    elif events:
        shown = "yes"
    else:
        shown = "no"
    if events:
        last = events[-1]
        last_non_test = last["non_test"]
        any_non_test = "yes" if any(
            e["non_test"] == "yes" for e in events) else \
            ("unknown" if any(e["non_test"] == "unknown"
                              for e in events) else "no")
    else:
        last = None
        last_non_test = "unknown" if not submitted else "no"
        any_non_test = last_non_test

    patch_paths, patch_source, patch_empty = _final_patch(
        data, sentinel_output)
    patch_non_test = _non_test(patch_paths)

    if patch_non_test == "no":
        token = "patch_test_only_or_empty"
    elif patch_non_test == "unknown":
        token = "unknown_patch"
    elif last_non_test == "yes":
        token = "must_edit_ok"
    elif last_non_test == "unknown":
        token = "patch_non_test_stat_unknown"
    else:
        token = "patch_non_test_stat_missing"

    return {
        "submitted": submitted,
        "submit_step": submit_step,
        "submit_evidence": source,
        "exit_status": exit_status,
        "total_steps": len(steps),
        "diff_stat_before_submit": shown,
        "diff_stat_count_before_submit": len(events),
        "diff_stat_seen_anywhere": seen_anywhere,
        "diff_stat_same_step_unordered": unordered,
        "last_stat_step": last["step"] if last else None,
        "last_stat_non_test": last_non_test,
        "last_stat_files": (len(last["paths"])
                            if last and last["paths"] is not None
                            else None),
        "last_stat_paths": last["paths"] if last else None,
        "any_stat_non_test": any_non_test,
        "patch_non_test": patch_non_test,
        "patch_empty": patch_empty,
        "patch_files": (len(patch_paths)
                        if patch_paths is not None else None),
        "patch_paths": patch_paths,
        "patch_source": patch_source,
        "verdict": token,
    }


def format_line(label, result, show_paths=False):
    parts = [
        f"{label}: verdict={result['verdict']}",
        f"submitted={'yes' if result['submitted'] else 'no'}",
        f"submit_step={result['submit_step']}",
        f"evidence={result['submit_evidence'] or 'none'}",
        f"diff_stat_before_submit="
        f"{result['diff_stat_before_submit']}",
        f"stat_count={result['diff_stat_count_before_submit']}",
        f"last_stat_step={result['last_stat_step']}",
        f"last_stat_non_test={result['last_stat_non_test']}",
        f"last_stat_files={result['last_stat_files']}",
        f"any_stat_non_test={result['any_stat_non_test']}",
        f"patch_non_test={result['patch_non_test']}",
        f"patch_empty={'yes' if result['patch_empty'] else 'no'}",
        f"patch_files={result['patch_files']}",
        f"patch_source={result['patch_source']}",
    ]
    if result["diff_stat_same_step_unordered"]:
        parts.append("flag=same_step_stat_order_unproven")
    if show_paths:
        parts.append(f"last_stat_paths={result['last_stat_paths']}")
        parts.append(f"patch_paths={result['patch_paths']}")
    return " ".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Must-edit readout per trajectory: was "
                    "git diff --stat shown before submit, did "
                    "it list a non-test file, did the final "
                    "patch touch a non-test file.")
    parser.add_argument("trajectories", nargs="+",
                        help="trajectory JSON files")
    parser.add_argument("--json", action="store_true",
                        help="print verdicts as JSON")
    parser.add_argument("--show-paths", action="store_true",
                        help="include stat and patch file paths")
    args = parser.parse_args(argv)
    results = []
    bad_input = False
    for index, name in enumerate(args.trajectories):
        try:
            data = json.loads(
                Path(name).read_text(encoding="utf-8"))
            result = check(data)
        except (OSError, ValueError) as error:
            print(f"error: traj{index + 1}: {error}",
                  file=sys.stderr)
            bad_input = True
            continue
        results.append((f"traj{index + 1}", result))
    summary = {}
    for _label, result in results:
        summary[result["verdict"]] = \
            summary.get(result["verdict"], 0) + 1
    if args.json:
        print(json.dumps(
            {"trajectories": [
                {"label": label, **{
                    k: v for k, v in result.items()
                    if args.show_paths
                    or k not in ("last_stat_paths", "patch_paths")}}
                for label, result in results],
             "summary": summary}, indent=2))
    else:
        for label, result in results:
            print(format_line(label, result, args.show_paths))
        counts = ", ".join(f"{token}={count}" for token, count
                           in sorted(summary.items()))
        print(f"summary: {counts or 'no readable trajectories'}")
    if bad_input:
        return 2
    return 0 if all(r["verdict"] == "must_edit_ok"
                    for _l, r in results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
