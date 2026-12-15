#!/usr/bin/env python3
"""First edit step in a trajectory, and how much ran before it.

Usage:
    python3 first_edit_detector.py run1.traj.json [run2.traj.json]
    python3 first_edit_detector.py run1.traj.json --json
    python3 first_edit_detector.py run1.traj.json \
        --worktree-prefix /tmp/repo

One line per trajectory, labeled traj1, traj2, ... in input
order. A step is one assistant message, numbered from 1, the
same counting submit_flow_probe.py uses. The line gives the step
of the first command that changed a file, the kind of command
it was, and the fraction of the run before it, defined as steps
before that step over total steps. When nothing matches, the
line says no edit explicitly. Commands are never printed; kinds
only, because a command can carry task text.

Two evidence classes, kept separate because they don't prove
the same thing:

1. Direct edit patterns in the command text. Definite: sed -i,
   perl/ruby -i, awk -i inplace, tee to a file, a > or >>
   redirect to a file, patch (not --dry-run), git apply (not
   --check/--stat/--numstat/--summary), cp/mv/install/ln/rm/
   chmod/dd of= onto a worktree path, git checkout --, git
   restore, git stash pop/apply, git reset --hard. A relative
   target path counts as a worktree path. That is a presumption,
   not a verification: the trajectory alone can't prove a file
   is tracked, and a redirect creating a brand new file counts
   even though git wouldn't call it tracked yet.
2. Diff evidence: a git diff, git diff --stat, or git status
   --porcelain/--short command whose observation shows changes.
   That proves an edit happened at or before that step, not
   that the diff command made it, so it is reported as a bound:
   first_diff_evidence_step, plus the last clean diff check
   before it when there is one. If diff evidence lands before
   the first direct edit pattern, the line flags it, because
   some earlier command edited through a shape this tool
   doesn't match.

Possible edits are reported apart from definite ones and never
promoted: an absolute target outside the worktree prefix, a
target with a shell variable or glob in it, an interactive
editor, or an in-place edit with no file argument it can see.

False positives handled: redirects to /tmp, /dev/null,
/dev/stdout, /dev/stderr, and /dev/fd paths don't count, and
neither do fd duplications (2>&1, >&2), numbered-fd redirects
(2>file, usually a log), process substitution, herestring, or
anything inside quotes or a heredoc body. sed -i and tee aimed
only at /tmp files don't count either. If the worktree itself
lives under /tmp, pass --worktree-prefix so paths under it count
again; without it, edits there are missed, and that is a known
false negative, not a silent one. Quoted redirect targets do
count (echo x > "src/a.py").

False negatives to know about: a script that writes files
(python fix.py, python -c with open(...,'w'), a test run that
rewrites a fixture) matches nothing here, and neither does
touch (mtime only, git diff stays empty). So "no edit" means
no edit command matched these patterns, and the verdict token
says no_edit_found rather than claiming the tree never changed.
Diff evidence is the cross-check for exactly that gap.

Assumed trajectory shape, same as submit_flow_probe.py: JSON
object with a "messages" list (or "trajectory" / "history", or
a bare list), assistant commands under extra.actions[].command
(tool_calls and fenced bash blocks also handled, UNTESTED),
observations as the following user/tool messages, possibly JSON
with "output" and "returncode". Real trajectories are NOT
OPENED here, and the pattern list is UNTESTED against real
command logs.

Exit codes: 0 = a definite first edit was found in every
trajectory, 1 = at least one trajectory has no definite edit
(no edit, possible only, or diff evidence only), 2 = bad input
(unreadable or malformed file, or a trajectory with no
assistant steps; lines for readable files are still printed).

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OBSERVATION_ROLES = ("user", "tool", "observation", "environment")
IGNORE_PREFIXES = ("/tmp/", "/dev/null", "/dev/stdout",
                   "/dev/stderr", "/dev/fd/")
REDIRECT_RE = re.compile(
    r"(?<![0-9&>])(>>?)\s*(\"[^\"]+\"|'[^']+'|[^\s;&|()<>]+)")
HEREDOC_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)")
GIT_DIFF_RE = re.compile(r"\bgit\b(?:\s+-C\s+\S+|\s+-\S+)*\s+diff\b")
GIT_STATUS_RE = re.compile(
    r"\bgit\b(?:\s+-C\s+\S+|\s+-\S+)*\s+status\b[^|;&\n]*"
    r"(--porcelain|--short|\s-s\b)")
PORCELAIN_RE = re.compile(r"^[ MADRCU?!]{2}\s+\S", re.MULTILINE)
STAT_LINE_RE = re.compile(
    r"^\s*.+?\s*\|\s*(?:\d+(?:\s.*)?|Bin\b.*)$", re.MULTILINE)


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
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict) \
            and isinstance(parsed.get("output"), str):
        return parsed["output"]
    return text


def _strip_heredocs(command):
    """Command with heredoc bodies removed, first lines kept."""
    kept = []
    delimiter = None
    for line in command.splitlines():
        if delimiter is not None:
            if line.strip() == delimiter:
                delimiter = None
            continue
        kept.append(line)
        match = HEREDOC_RE.search(line)
        if match and "<<<" not in line:
            delimiter = match.group(1)
    return "\n".join(kept)


def _quote_spans(line):
    spans = []
    for match in re.finditer(r"\"[^\"]*\"|'[^']*'", line):
        spans.append((match.start(), match.end()))
    return spans


def _in_spans(position, spans):
    return any(start <= position < end for start, end in spans)


def _strip_quotes(line):
    return re.sub(r"\"[^\"]*\"|'[^']*'", "''", line)


def classify_target(target, worktree_prefix=None):
    """definite, possible, or ignore for one write target."""
    target = target.strip().strip("\"'")
    if not target or target == "-" or target.startswith("&"):
        return "ignore"
    if "$" in target or "*" in target or "?" in target:
        return "possible"
    if worktree_prefix and (
            target == worktree_prefix
            or target.startswith(worktree_prefix.rstrip("/") + "/")):
        return "definite"
    if target.startswith(IGNORE_PREFIXES) or target == "/tmp":
        return "ignore"
    if target.startswith("/"):
        return "possible"
    return "definite"


def _targets_verdict(targets, worktree_prefix):
    verdicts = [classify_target(t, worktree_prefix)
                for t in targets]
    if "definite" in verdicts:
        return "definite"
    if "possible" in verdicts:
        return "possible"
    return "ignore"


def _file_args(segment, skip_first_non_option=False):
    """Non-option tokens after the command word in a segment."""
    tokens = segment.split()
    args = []
    for token in tokens[1:]:
        if token.startswith("-") and token != "-":
            continue
        args.append(token)
    if skip_first_non_option and args:
        args = args[1:]
    return args


def scan_command(command, worktree_prefix=None):
    """[(kind, verdict), ...] edit hits in one command string.

    Verdict is definite or possible. Ignored shapes (a redirect
    to /tmp, an fd duplication) produce no hit at all.
    """
    hits = []
    text = _strip_heredocs(command)
    for line in text.splitlines():
        spans = _quote_spans(line)
        stripped = line.strip()
        if not stripped.startswith(("[[", "((")):
            for match in REDIRECT_RE.finditer(line):
                if _in_spans(match.start(), spans):
                    continue
                if line[:match.start()].rstrip().endswith("<"):
                    continue  # herestring or process input
                verdict = classify_target(match.group(2),
                                          worktree_prefix)
                if verdict != "ignore":
                    hits.append(("redirect", verdict))
        plain = _strip_quotes(line)
        for segment in re.split(r"&&|\|\||;|\|", plain):
            segment = segment.strip()
            if not segment:
                continue
            hits.extend(_scan_segment(segment, worktree_prefix))
    return hits


def _scan_segment(segment, worktree_prefix):
    hits = []
    words = segment.split()
    first = words[0] if words else ""
    # Skip env assignments and sudo for the first-word checks.
    index = 0
    while index < len(words) and (
            re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[index])
            or words[index] == "sudo"):
        index += 1
    first = words[index] if index < len(words) else ""

    if first in ("sed", "xargs", "find") and re.search(
            r"\bsed\b[^|;&]*\s(-[A-Za-z]*i\b|--in-place)",
            segment):
        files = _file_args(segment[segment.index("sed"):],
                           skip_first_non_option=True)
        verdict = _targets_verdict(files, worktree_prefix) \
            if files else "possible"
        if verdict != "ignore":
            hits.append(("sed_in_place", verdict))
    if first in ("perl", "ruby") and re.search(
            r"\s-[A-Za-z]*i\b", segment):
        hits.append(("interpreter_in_place", "definite"))
    if first in ("awk", "gawk") and re.search(
            r"-i\s+inplace\b", segment):
        hits.append(("awk_in_place", "definite"))
    tee = re.search(r"\btee\b(.*)$", segment)
    if tee and first in ("tee", "xargs"):
        files = [t for t in tee.group(1).split()
                 if not t.startswith("-")]
        verdict = _targets_verdict(files, worktree_prefix) \
            if files else "ignore"
        if verdict != "ignore":
            hits.append(("tee", verdict))
    if first == "patch" and "--dry-run" not in segment:
        hits.append(("patch", "definite"))
    if first == "git" and re.search(
            r"\bgit\b(?:\s+-C\s+\S+|\s+-\S+)*\s+apply\b",
                 segment) and not re.search(
                     r"--(check|stat|numstat|summary)\b", segment):
        hits.append(("git_apply", "definite"))
    if first == "git" and re.search(
            r"\bgit\b(?:\s+-C\s+\S+|\s+-\S+)*\s+"
            r"(checkout\s+--|restore\b|stash\s+(pop|apply)\b"
            r"|reset\s+--hard\b)", segment):
        hits.append(("git_tree_change", "definite"))
    if first in ("cp", "mv", "install", "ln"):
        args = _file_args(" ".join(words[index:]))
        verdict = _targets_verdict(args[-1:], worktree_prefix) \
            if args else "possible"
        if verdict != "ignore":
            hits.append((first, verdict))
    if first in ("rm", "chmod", "truncate"):
        args = _file_args(" ".join(words[index:]))
        verdict = _targets_verdict(args, worktree_prefix) \
            if args else "possible"
        if verdict != "ignore":
            hits.append((first, verdict))
    dd = re.search(r"\bof=(\S+)", segment) \
        if first == "dd" else None
    if dd:
        verdict = classify_target(dd.group(1), worktree_prefix)
        if verdict != "ignore":
            hits.append(("dd", verdict))
    if first in ("vi", "vim", "nvim", "nano", "emacs", "ed", "ex"):
        hits.append(("editor", "possible"))
    return hits


def _diff_evidence(commands, observations):
    """True (changes shown), False (clean), or None (no check)."""
    checks = [c for c in commands
              if GIT_DIFF_RE.search(c) or GIT_STATUS_RE.search(c)]
    if not checks or not observations:
        return None
    output = "\n".join(observations)
    if "diff --git" in output or STAT_LINE_RE.search(output) \
            or PORCELAIN_RE.search(output):
        return True
    return False


def detect(data, worktree_prefix=None):
    """First-edit verdict dict for one trajectory."""
    messages = messages_of(data)
    steps = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        if message.get("role") == "assistant":
            steps.append({"commands": commands_of(message),
                          "observations": []})
        elif message.get("role") in OBSERVATION_ROLES and steps:
            steps[-1]["observations"].append(
                unwrap_observation(message_text(message)))
    if not steps:
        raise ValueError("trajectory has no assistant steps")

    first_definite = None
    first_possible = None
    first_evidence = None
    last_clean = None
    clean_before_evidence = None
    for step_index, step in enumerate(steps, start=1):
        for command in step["commands"]:
            for kind, verdict in scan_command(command,
                                              worktree_prefix):
                hit = {"step": step_index, "kind": kind}
                if verdict == "definite" \
                        and first_definite is None:
                    first_definite = hit
                if verdict == "possible" \
                        and first_possible is None:
                    first_possible = hit
        evidence = _diff_evidence(step["commands"],
                                  step["observations"])
        if evidence is True and first_evidence is None:
            first_evidence = step_index
            clean_before_evidence = last_clean
        elif evidence is False:
            last_clean = step_index

    total = len(steps)
    if first_definite:
        verdict = "edit_found"
        fraction = (first_definite["step"] - 1) / total
    elif first_evidence is not None:
        verdict = "no_direct_edit_diff_evidence"
        fraction = None
    elif first_possible:
        verdict = "possible_edit_only"
        fraction = None
    else:
        verdict = "no_edit_found"
        fraction = None
    return {
        "total_steps": total,
        "verdict": verdict,
        "first_edit_step": first_definite["step"]
            if first_definite else None,
        "first_edit_kind": first_definite["kind"]
            if first_definite else None,
        "steps_before_first_edit": first_definite["step"] - 1
            if first_definite else None,
        "fraction_before_first_edit": fraction,
        "first_possible_edit_step": first_possible["step"]
            if first_possible else None,
        "first_possible_edit_kind": first_possible["kind"]
            if first_possible else None,
        "first_diff_evidence_step": first_evidence,
        "last_clean_diff_step_before_evidence":
            clean_before_evidence,
        "diff_evidence_before_first_edit": bool(
            first_definite and first_evidence is not None
            and first_evidence < first_definite["step"]),
    }


def format_line(label, result):
    if result["verdict"] == "edit_found":
        head = (f"{label}: first edit at step "
                f"{result['first_edit_step']} of "
                f"{result['total_steps']} "
                f"({result['first_edit_kind']}), "
                f"{result['fraction_before_first_edit']:.1%} "
                "of the run before it")
    elif result["verdict"] == "no_edit_found":
        head = (f"{label}: no edit found in "
                f"{result['total_steps']} step(s) "
                "(no edit command matched; a script writing "
                "files wouldn't match either)")
    elif result["verdict"] == "no_direct_edit_diff_evidence":
        head = (f"{label}: no direct edit command, but diff "
                f"evidence at step "
                f"{result['first_diff_evidence_step']} of "
                f"{result['total_steps']} (edit at or before "
                "that step")
        if result["last_clean_diff_step_before_evidence"]:
            head += (", after clean diff check at step "
                     f"{result['last_clean_diff_step_before_evidence']}")
        head += ")"
    else:
        head = (f"{label}: possible edit only, at step "
                f"{result['first_possible_edit_step']} of "
                f"{result['total_steps']} "
                f"({result['first_possible_edit_kind']})")
    extras = []
    if result["diff_evidence_before_first_edit"]:
        extras.append(
            "flag: diff evidence at step "
            f"{result['first_diff_evidence_step']} predates the "
            "first matched edit command, so an earlier command "
            "edited through an unmatched shape")
    if result["first_possible_edit_step"] and (
            result["first_edit_step"] is None
            or result["first_possible_edit_step"]
            < result["first_edit_step"]):
        extras.append(
            "possible edit at step "
            f"{result['first_possible_edit_step']} "
            f"({result['first_possible_edit_kind']})")
    return head + ("; " + "; ".join(extras) if extras else "")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Step of the first edit command in a "
                    "trajectory and the fraction of the run "
                    "before it, or an explicit no edit.")
    parser.add_argument("trajectories", nargs="+",
                        help="trajectory JSON files")
    parser.add_argument("--worktree-prefix",
                        help="absolute worktree path; targets "
                             "under it count even under /tmp")
    parser.add_argument("--json", action="store_true",
                        help="print verdicts as JSON")
    args = parser.parse_args(argv)
    results = []
    bad_input = False
    for index, name in enumerate(args.trajectories):
        try:
            data = json.loads(
                Path(name).read_text(encoding="utf-8"))
            result = detect(data, args.worktree_prefix)
        except (OSError, ValueError) as error:
            print(f"error: traj{index + 1}: {error}",
                  file=sys.stderr)
            bad_input = True
            continue
        results.append((f"traj{index + 1}", result))
    if args.json:
        print(json.dumps(
            [{"label": label, **result}
             for label, result in results], indent=2))
    else:
        for label, result in results:
            print(format_line(label, result))
    if bad_input:
        return 2
    return 0 if results and all(
        r["verdict"] == "edit_found" for _l, r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
