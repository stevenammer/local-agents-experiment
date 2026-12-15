#!/usr/bin/env python3
"""Compare two mini-swe-agent trajectories of the same task, offline.

For replicate runs: step counts, which files each run edited, the
first divergent command, and final patch overlap.

Usage:
    python3 traj_diff.py run_a.traj.json run_b.traj.json [--json]
                         [--fail-on-divergence]

Exit code: 0 = comparison done, 1 = only with --fail-on-divergence
when the command sequences differ, 2 = unreadable input.

Assumptions (documented because no real trajectory was opened for this
job; shapes follow TRAJECTORY_ANALYZER.py from queue 4):

- Top level is a JSON object with a ``messages`` list and
  ``trajectory_format`` ``mini-swe-agent-1.1``. Other formats warn
  and are still compared.
- Commands live in assistant messages at ``extra.actions``, a list of
  dicts with a ``command`` string (plain strings also accepted). That
  shape is UNVERIFIED against a real file. Fallback, labeled
  ``content_fence``: fenced code blocks in assistant text when a
  message has no usable actions.
- "Step" is the 1-based ordinal of an assistant message among all
  assistant messages. Step count is therefore the assistant message
  count, reported next to total messages and total commands.
- Same-task check: if both files carry an id under any of
  ``info.instance_id``, ``info.task_id``, ``instance_id``, or
  ``task_id`` and the ids differ, that is a warning, not an error.
  Absent ids, sameness is the caller's claim, not verified here.
- Final patch location is UNVERIFIED. The first non-empty string
  found among ``info.submission``, ``info.patch``,
  ``info.model_patch``, ``submission``, ``patch``, ``model_patch``
  is used, and the key it came from is reported. If neither run has
  one, patch overlap is reported as unavailable, never as zero.
- Files edited is a heuristic union of two sources, each file labeled
  with its basis: ``patch`` (paths from the final patch headers) and
  ``command`` (redirection targets, tee arguments, ``sed -i`` file
  arguments, touch arguments). Command inference misses edits made
  inside Python scripts and can catch a redirection that only wrote
  a log. Treat the patch list as ground truth for the final state
  and the command list as "touched along the way".
- Command comparison collapses runs of whitespace and nothing else.
  Two commands that differ only in quoting or flag order count as
  divergent; that is deliberate, because this tool reports where
  replicates parted, not whether the difference mattered.
- Patch overlap: file-set Jaccard plus added-line and removed-line
  set Jaccard (lines stripped of trailing whitespace, patch headers
  excluded, duplicates collapsed). Identical patch text is reported
  separately. An empty patch on both sides is "identical" with
  overlap n/a, not 1.0, because there is nothing to overlap.
"""

import argparse
import json
import re
import shlex
import sys

EXPECTED_FORMAT = "mini-swe-agent-1.1"
FENCE_RE = re.compile(r"```(?:bash|sh|shell)?[ \t]*\n(.*?)```", re.DOTALL)
PATCH_KEYS = ("submission", "patch", "model_patch")
ID_KEYS = ("instance_id", "task_id")
REDIRECT_RE = re.compile(r"(?<![0-9&])>>?\s*([^\s;|&<>]+)")
DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
PLUS_FILE_RE = re.compile(r"^\+\+\+ (?:b/)?(\S+)")
MINUS_FILE_RE = re.compile(r"^--- (?:a/)?(\S+)")


def message_text(message):
    """Return message content as text (str, list of parts, or other)."""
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
                else:
                    parts.append(json.dumps(part, sort_keys=True))
            else:
                parts.append(json.dumps(part, sort_keys=True))
        return "".join(parts)
    if content is None:
        return ""
    return json.dumps(content, sort_keys=True)


def extract_commands(data):
    """List commands from a parsed trajectory. Returns (commands, warnings).

    Same convention as egress_check.py; duplicated on purpose so each
    tool stands alone. Each command: step, message_index,
    action_index, command, source.
    """
    if not isinstance(data, dict):
        raise ValueError("trajectory top level is not a JSON object")
    messages = data.get("messages")
    if not isinstance(messages, list):
        raise ValueError("trajectory does not have a messages list")

    warnings = []
    fmt = data.get("trajectory_format")
    if fmt != EXPECTED_FORMAT:
        warnings.append(
            "trajectory_format is %r, not %r; field meanings are "
            "UNVERIFIED for this file" % (fmt, EXPECTED_FORMAT)
        )

    commands = []
    step = 0
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            warnings.append("messages[%d] is not an object; skipped" % index)
            continue
        if message.get("role") != "assistant":
            continue
        step += 1
        extra = message.get("extra") or {}
        actions = extra.get("actions") if isinstance(extra, dict) else None
        found = []
        if isinstance(actions, list):
            for action in actions:
                if isinstance(action, dict) and isinstance(action.get("command"), str):
                    found.append(action["command"])
                elif isinstance(action, str):
                    found.append(action)
        if found:
            for action_index, command in enumerate(found):
                commands.append({
                    "step": step,
                    "message_index": index,
                    "action_index": action_index,
                    "command": command,
                    "source": "extra.actions",
                })
        else:
            for action_index, block in enumerate(FENCE_RE.findall(message_text(message))):
                if block.strip():
                    commands.append({
                        "step": step,
                        "message_index": index,
                        "action_index": action_index,
                        "command": block.strip("\n"),
                        "source": "content_fence",
                    })
    return commands, warnings


def find_patch(data):
    """Return (patch_text, source_key) or (None, None)."""
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    for container, prefix in ((info, "info."), (data, "")):
        for key in PATCH_KEYS:
            value = container.get(key)
            if isinstance(value, str) and value.strip():
                return value, prefix + key
    return None, None


def find_task_id(data):
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    for container in (info, data):
        for key in ID_KEYS:
            value = container.get(key)
            if isinstance(value, (str, int)) and str(value):
                return str(value)
    return None


def parse_patch(text):
    """Files, added lines, removed lines from unified diff text."""
    files = set()
    added = set()
    removed = set()
    if not text:
        return files, added, removed
    for line in text.splitlines():
        match = DIFF_GIT_RE.match(line)
        if match:
            files.add(match.group(2).strip())
            continue
        match = PLUS_FILE_RE.match(line)
        if match:
            if match.group(1) != "/dev/null":
                files.add(match.group(1))
            continue
        match = MINUS_FILE_RE.match(line)
        if match:
            if match.group(1) != "/dev/null":
                files.add(match.group(1))
            continue
        if line.startswith("+"):
            added.add(line[1:].rstrip())
        elif line.startswith("-"):
            removed.add(line[1:].rstrip())
    return files, added, removed


def clean_path(token):
    token = token.strip().strip("'\"")
    if token.startswith("./"):
        token = token[2:]
    return token


def files_from_command(command):
    """Heuristic edited-file paths from one shell command."""
    files = set()
    for match in REDIRECT_RE.finditer(command):
        path = clean_path(match.group(1))
        if path and path != "/dev/null" and not path.startswith("&"):
            files.add(path)
    for segment in re.split(r"(?:&&|\|\||[;&|\n])", command):
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()
        # Drop leading assignments and sudo so the program is first.
        while tokens and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0])
                          or tokens[0] == "sudo"):
            tokens = tokens[1:]
        if not tokens:
            continue
        program = tokens[0].rsplit("/", 1)[-1]
        args = [t for t in tokens[1:] if not t.startswith("-")]
        if program == "tee":
            files.update(clean_path(a) for a in args)
        elif program == "touch":
            files.update(clean_path(a) for a in args)
        elif program == "sed" and any(
            t == "-i" or t.startswith("-i") or t == "--in-place"
            for t in tokens[1:]
        ):
            # First non-option argument is the script; the rest are files.
            files.update(clean_path(a) for a in args[1:])
    return {f for f in files if f and f != "/dev/null"}


def summarize(data):
    """Per-run summary. Pure function, no I/O."""
    commands, warnings = extract_commands(data)
    messages = data["messages"]
    patch, patch_source = find_patch(data)
    patch_files, added, removed = parse_patch(patch)

    edited = {}
    for path in patch_files:
        edited.setdefault(path, set()).add("patch")
    for entry in commands:
        for path in files_from_command(entry["command"]):
            edited.setdefault(path, set()).add("command")

    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    return {
        "trajectory_format": data.get("trajectory_format"),
        "task_id": find_task_id(data),
        "exit_status": info.get("exit_status"),
        "message_count": len(messages),
        "step_count": sum(
            1 for m in messages
            if isinstance(m, dict) and m.get("role") == "assistant"
        ),
        "command_count": len(commands),
        "commands": commands,
        "files_edited": {
            path: sorted(basis) for path, basis in sorted(edited.items())
        },
        "patch_source": patch_source,
        "patch_files": sorted(patch_files),
        "_patch_text": patch,
        "_added": added,
        "_removed": removed,
        "warnings": warnings,
    }


def normalize(command):
    return " ".join(command.split())


def first_divergence(commands_a, commands_b):
    """First position where command sequences differ, or None."""
    shared = min(len(commands_a), len(commands_b))
    for i in range(shared):
        if normalize(commands_a[i]["command"]) != normalize(commands_b[i]["command"]):
            return {
                "command_number": i + 1,
                "a": commands_a[i],
                "b": commands_b[i],
            }
    if len(commands_a) != len(commands_b):
        return {
            "command_number": shared + 1,
            "a": commands_a[shared] if len(commands_a) > shared else None,
            "b": commands_b[shared] if len(commands_b) > shared else None,
        }
    return None


def jaccard(set_a, set_b):
    union = set_a | set_b
    if not union:
        return None
    return len(set_a & set_b) / len(union)


def patch_overlap(summary_a, summary_b):
    if summary_a["_patch_text"] is None or summary_b["_patch_text"] is None:
        missing = []
        if summary_a["_patch_text"] is None:
            missing.append("a")
        if summary_b["_patch_text"] is None:
            missing.append("b")
        return {"available": False, "missing_from": missing}
    files_a, files_b = set(summary_a["patch_files"]), set(summary_b["patch_files"])
    return {
        "available": True,
        "identical_text": summary_a["_patch_text"] == summary_b["_patch_text"],
        "files_a": sorted(files_a),
        "files_b": sorted(files_b),
        "files_both": sorted(files_a & files_b),
        "files_only_a": sorted(files_a - files_b),
        "files_only_b": sorted(files_b - files_a),
        "file_jaccard": jaccard(files_a, files_b),
        "added_lines_a": len(summary_a["_added"]),
        "added_lines_b": len(summary_b["_added"]),
        "added_lines_both": len(summary_a["_added"] & summary_b["_added"]),
        "added_line_jaccard": jaccard(summary_a["_added"], summary_b["_added"]),
        "removed_lines_a": len(summary_a["_removed"]),
        "removed_lines_b": len(summary_b["_removed"]),
        "removed_lines_both": len(summary_a["_removed"] & summary_b["_removed"]),
        "removed_line_jaccard": jaccard(summary_a["_removed"], summary_b["_removed"]),
    }


def compare(data_a, data_b):
    """Compare two parsed trajectories. Pure function, no I/O."""
    a = summarize(data_a)
    b = summarize(data_b)
    warnings = ["a: " + w for w in a["warnings"]] + ["b: " + w for w in b["warnings"]]
    if a["task_id"] and b["task_id"] and a["task_id"] != b["task_id"]:
        warnings.append(
            "task ids differ (%r vs %r); these may not be the same task"
            % (a["task_id"], b["task_id"])
        )
    divergence = first_divergence(a["commands"], b["commands"])
    files_a, files_b = set(a["files_edited"]), set(b["files_edited"])
    result = {
        "a": {k: v for k, v in a.items() if not k.startswith("_")},
        "b": {k: v for k, v in b.items() if not k.startswith("_")},
        "step_delta_b_minus_a": b["step_count"] - a["step_count"],
        "command_delta_b_minus_a": b["command_count"] - a["command_count"],
        "files_both": sorted(files_a & files_b),
        "files_only_a": sorted(files_a - files_b),
        "files_only_b": sorted(files_b - files_a),
        "first_divergence": divergence,
        "patch_overlap": patch_overlap(a, b),
        "warnings": warnings,
    }
    return result


def preview(command, limit=200):
    if command is None:
        return "<no more commands>"
    text = " ".join(command.split())
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return text


def fmt_jaccard(value):
    return "n/a" if value is None else "%.3f" % value


def format_report(path_a, path_b, result):
    a, b = result["a"], result["b"]
    lines = []
    lines.append("a: %s" % path_a)
    lines.append("b: %s" % path_b)
    for warning in result["warnings"]:
        lines.append("WARNING: " + warning)
    lines.append("")
    lines.append("Steps (assistant messages): a=%d b=%d delta=%+d"
                 % (a["step_count"], b["step_count"],
                    result["step_delta_b_minus_a"]))
    lines.append("Messages: a=%d b=%d" % (a["message_count"], b["message_count"]))
    lines.append("Commands: a=%d b=%d delta=%+d"
                 % (a["command_count"], b["command_count"],
                    result["command_delta_b_minus_a"]))
    lines.append("exit_status: a=%r b=%r" % (a["exit_status"], b["exit_status"]))
    lines.append("")
    for label, summary in (("a", a), ("b", b)):
        lines.append("Files edited by %s (heuristic, basis in brackets):" % label)
        if summary["files_edited"]:
            for path, basis in summary["files_edited"].items():
                lines.append("  %s [%s]" % (path, "+".join(basis)))
        else:
            lines.append("  none detected")
    lines.append("Edited by both: %s" % (", ".join(result["files_both"]) or "none"))
    lines.append("Only a: %s" % (", ".join(result["files_only_a"]) or "none"))
    lines.append("Only b: %s" % (", ".join(result["files_only_b"]) or "none"))
    lines.append("")
    divergence = result["first_divergence"]
    if divergence is None:
        lines.append("First divergent command: none, command sequences match")
    else:
        lines.append("First divergent command: #%d" % divergence["command_number"])
        for label in ("a", "b"):
            entry = divergence[label]
            if entry is None:
                lines.append("  %s: <no more commands>" % label)
            else:
                lines.append("  %s (step %d, message %d): %s"
                             % (label, entry["step"], entry["message_index"],
                                preview(entry["command"])))
    lines.append("")
    overlap = result["patch_overlap"]
    lines.append("Final patch: a from %r, b from %r"
                 % (a["patch_source"], b["patch_source"]))
    if not overlap["available"]:
        lines.append("Patch overlap: unavailable, no patch found in %s"
                     % " and ".join(overlap["missing_from"]))
    else:
        lines.append("Patch identical text: %s" % overlap["identical_text"])
        lines.append("Patch files both: %s"
                     % (", ".join(overlap["files_both"]) or "none"))
        lines.append("Patch files only a: %s"
                     % (", ".join(overlap["files_only_a"]) or "none"))
        lines.append("Patch files only b: %s"
                     % (", ".join(overlap["files_only_b"]) or "none"))
        lines.append("File Jaccard: %s" % fmt_jaccard(overlap["file_jaccard"]))
        lines.append("Added lines: a=%d b=%d both=%d Jaccard=%s"
                     % (overlap["added_lines_a"], overlap["added_lines_b"],
                        overlap["added_lines_both"],
                        fmt_jaccard(overlap["added_line_jaccard"])))
        lines.append("Removed lines: a=%d b=%d both=%d Jaccard=%s"
                     % (overlap["removed_lines_a"], overlap["removed_lines_b"],
                        overlap["removed_lines_both"],
                        fmt_jaccard(overlap["removed_line_jaccard"])))
    return "\n".join(lines) + "\n"


def load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare two mini-swe-agent trajectories of one task."
    )
    parser.add_argument("path_a", help="first trajectory JSON file")
    parser.add_argument("path_b", help="second trajectory JSON file")
    parser.add_argument("--json", action="store_true",
                        help="print the comparison as JSON instead of text")
    parser.add_argument("--fail-on-divergence", action="store_true",
                        help="exit 1 when command sequences differ")
    args = parser.parse_args(argv)

    datas = []
    for path in (args.path_a, args.path_b):
        try:
            datas.append(load(path))
        except OSError as exc:
            print("cannot read %s: %s" % (path, exc), file=sys.stderr)
            return 2
        except ValueError as exc:
            print("%s is not valid JSON: %s" % (path, exc), file=sys.stderr)
            return 2
    try:
        result = compare(datas[0], datas[1])
    except ValueError as exc:
        print("cannot compare: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(
            {"path_a": args.path_a, "path_b": args.path_b, **result},
            indent=2, sort_keys=True,
        ))
    else:
        sys.stdout.write(format_report(args.path_a, args.path_b, result))
    if args.fail_on_divergence and result["first_divergence"] is not None:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
