#!/usr/bin/env python3
"""Report the five biggest observations per task, with the
first word of the command that produced each one.

Usage:
    python3 top_obs_commands.py run_dir [...]
    python3 top_obs_commands.py run.traj.json [...]

Why: queue 19 (doc 43) asks which kind of command makes
the big observations, so a cap or a filter can aim at the
right thing. The answer here is lengths plus one word per
observation, for example cat, grep, python, pytest, or ls.
Never the full command, never any observation content,
never a path, a task text, or a task id. Counts only, one
line per task, plus a self-check line at the end.

Real format (doc 43; real trajectories NOT OPENED here,
UNTESTED against a real capture): the top level is an
object with a "messages" list. An assistant message's
commands are in extra.actions, a list of dicts each with
a "command" value. The observation is the next
non-assistant message. The defensive fallbacks and the
length logic below are copied from obs_size_trend.py
(queue 18, doc 42, which ran on real files) so lengths
agree across tools; the command mapping itself is new
and UNTESTED on real data. Every test fixture is
synthetic.

Output, one line per task:
    label: observations=N opening_messages=M top5=L:word,...
top5 lists up to five entries, biggest first, each entry
a character length, a colon, and one sanitized word.
Fewer than five eligible observations prints what there
is. Zero eligible observations prints top5=none and
fails closed (see below), it doesn't invent entries.
No aggregate first-word counts line: doc 43 says one
line per task, so aggregation is the reader's job.

Which messages count:
  - An observation is a non-assistant message, using
    obs_size_trend's rule: role "assistant"
    (case-insensitive) is assistant; a missing or unknown
    role with an extra.actions list is assistant; an
    explicit non-assistant role wins over a stray
    extra.actions list.
  - Opening messages (non-assistant messages before the
    first assistant message, typically system and user
    prompts) are excluded from the top five, because no
    command produced them, and a big opening prompt
    would otherwise crowd out the command signal this
    tool exists for. They're counted separately as
    opening_messages on the same line, so the exclusion
    is visible, never silent. Their lengths are not
    printed; obs_size_trend already reports those.
  - Every later non-assistant message is an eligible
    observation and maps to the most recent assistant
    message before it. If several non-assistant messages
    follow one assistant message with no assistant
    message between, they all map to that same assistant
    message (assumption, NOT OPENED: the real harness is
    expected to alternate, so this should rarely bite).
  - The overflow cutoff is copied from obs_size_trend:
    if info.exit_status names ContextWindowExceededError
    and a message is itself an overflow marker, that
    message and everything after it are excluded. The
    exit string is never printed.

Observation length, copied from obs_size_trend so the
numbers match file for file: characters are Python
string length (Unicode code points), not bytes or
tokens. A string content counts its length; a list
counts the sum of its parts, where a part is a string
or a dict whose "text" or "content" value is a string
or a nested list of parts; a dict content is one such
part; missing or null content counts 0. Anything else
counts 0 and is tallied as malformed in the self-check
line instead of being guessed at. Assistant content and
command text are never counted.

Which word, the privacy core of this tool. The word
must never be able to carry task text, a path, or an
id, so extraction is narrow and anything odd collapses
to a marker:
  - Exactly one action in the mapped assistant message:
    that action's command gives the word. More than one
    action: the word is "multi", because guessing which
    action produced the observation would be inventing
    data (assumption: one combined observation comes
    back; if the real harness returns one observation
    per action, this tool can't tell them apart and says
    so). Zero actions, a missing extra, a non-dict
    action, a missing or non-string command, or an
    empty or whitespace-only command: the word is
    "none".
  - First word extraction from a command string: split
    on whitespace, no shell parsing (shell parsing would
    strip quotes and could surface a quoted string as
    if it were a program name). Leading environment
    assignments (NAME=value, NAME a valid identifier)
    are skipped; if an assignment value contains a
    quote character the word is "other", because a
    quoted value can contain spaces and the next token
    might be value text, not a program. A bare leading
    "sudo" or "env" is skipped once each in turn, then
    environment assignments may follow again; sudo or
    env with flags (the next token starts with "-")
    gives "other" rather than guessing which flag takes
    an argument. A path prefix is stripped to the last
    component, so /usr/bin/grep and ./run.sh give grep
    and run.sh. Trailing shell separators ; & | are
    stripped, so "cat;" gives cat, but a token with a
    separator inside it, like cat&&ls, gives "other".
  - Sanitizer: the result must match a letter followed
    by up to 15 letters, digits, dots, underscores, or
    hyphens (16 characters total), or the word is
    "other". Longer tokens become "other", they aren't
    truncated, because a truncated prefix could still
    carry text. Flags as the first token (-la), numbers,
    quoted strings, tokens with slashes left inside,
    and anything with other punctuation all become
    "other". Case is kept as written. A real program
    literally named multi, none, or other would be
    indistinguishable from a marker; that's accepted
    and noted here. Residual risk, stated plainly: a
    short identifier typed as the first word of a
    command would pass the sanitizer, because no
    sanitizer can tell it from a program name. The
    length cap bounds that leak to 16 characters.

Ties: equal lengths keep the earlier observation first
(deterministic, list order), so reruns agree.

Inputs, like the sibling tools: files and directories
can be mixed, in argument order. A directory is searched
recursively for .json files in sorted path order. The
label is the file name stem only, never a path, and
duplicate stems get a #2, #3, ... suffix. Valid JSON
with no messages list anywhere (a receipt file in the
run directory, say) is skipped quietly with one summary
line, skipped_non_trajectory_json=N, printed only when
N is above zero, just before the self-check line.
Invalid JSON, an unreadable file, a missing argument
path, a directory with no .json files, a trajectory
with zero eligible observations, and the case where
every input was skipped and no trajectory was read at
all, all fail closed with exit code 2 and a plain
reason on stderr carrying the stem label only. Good
files still print when another file fails.

Self-check: the last line is always
    self_check=ok tasks=N observations_total=N
    opening_messages_total=N top5_entries=N
    malformed_content=N sorted_descending=yes
    words_sanitized=yes counts_consistent=yes
(with the counts as separate fields). It verifies, per
task, that top5 lengths are sorted descending with ties
in list order, that the entry count is min(5,
observations), that every printed word passes the
sanitizer or is a marker, and that assistant plus
non-assistant plus malformed messages equals messages
before the cutoff. If any check fails the line says
self_check=fail with the failed field as no, and the
exit code is 2. The self-check verifies internal
consistency only; bad input still fails through the
exit code and stderr even when self_check=ok.

Exit codes: 0 = every trajectory read fine and had at
least one eligible observation (skipped non-trajectory
JSON doesn't count against this), 2 = bad input, zero
eligible observations in a trajectory, no trajectory
read at all, or a failed self-check.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OVERFLOW_NEEDLE = "contextwindowexceedederror"
MARKER_ROLES = {"error", "exit", "system_error"}
NON_ASSISTANT_ROLES = {
    "system", "user", "tool", "function", "environment",
    "error", "exit", "system_error",
}
MARKER_WORDS = {"multi", "none", "other"}
TOP_N = 5
MAX_WORD_LEN = 16
WORD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]{0,15}$")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _normalized(text):
    """Lowercase alphanumeric only, for the overflow match."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def contains_overflow(text):
    """True if a string names the overflow error, any spelling."""
    return isinstance(text, str) \
        and OVERFLOW_NEEDLE in _normalized(text)


def messages_of(data):
    """The messages list, or ValueError with a safe message."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("messages", "trajectory", "history"):
            if isinstance(data.get(key), list):
                return data[key]
    raise ValueError(
        "can't find a messages list: expected a JSON object "
        "with a messages list, or a top-level list of messages")


def exit_status_of(data):
    """The exit string or None. Copied from obs_size_trend."""
    raw = None
    found = False
    if isinstance(data, dict):
        info = data.get("info")
        if isinstance(info, dict) and "exit_status" in info:
            raw = info["exit_status"]
            found = True
        elif "exit_status" in data:
            raw = data["exit_status"]
            found = True
    if found and isinstance(raw, str):
        return raw
    return None


def role_of(message):
    role = message.get("role")
    if isinstance(role, str) and role.strip():
        return role.strip().lower()
    return None


def has_extra_actions(message):
    extra = message.get("extra")
    return isinstance(extra, dict) \
        and isinstance(extra.get("actions"), list)


def is_assistant(message):
    """True for an assistant message, obs_size_trend's rule."""
    role = role_of(message)
    by_role = role == "assistant"
    by_extra = has_extra_actions(message) \
        and role not in NON_ASSISTANT_ROLES
    return by_role or by_extra


def content_length(content):
    """(characters, malformed) for one content value.

    Copied from obs_size_trend so lengths agree across
    tools. Counts characters only, never the content.
    """
    if content is None:
        return 0, 0
    if isinstance(content, str):
        return len(content), 0
    if isinstance(content, list):
        total = 0
        malformed = 0
        for part in content:
            length, bad = _part_length(part)
            total += length
            malformed += bad
        return total, malformed
    if isinstance(content, dict):
        return _part_length(content)
    return 0, 1


def _part_length(part):
    if isinstance(part, str):
        return len(part), 0
    if isinstance(part, list):
        total = 0
        malformed = 0
        for sub in part:
            length, bad = _part_length(sub)
            total += length
            malformed += bad
        return total, malformed
    if isinstance(part, dict):
        for key in ("text", "content"):
            if key in part:
                value = part[key]
                if isinstance(value, (str, list, dict)):
                    return content_length(value)
                if value is None:
                    return 0, 0
                return 0, 1
        return 0, 1
    if part is None:
        return 0, 0
    return 0, 1


def _content_text(content):
    """Content as text for marker matching only, never printed."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_content_text(part) for part in content)
    if isinstance(content, dict):
        for key in ("text", "content"):
            if key in content:
                return _content_text(content[key])
    return ""


def is_overflow_marker(message):
    """True for a message that itself records the overflow.

    Same narrow rule as obs_size_trend: an exit_status or
    error field naming the error, or an error-style role
    whose content names it. Tool output mentioning the
    name doesn't qualify.
    """
    if is_assistant(message):
        return False
    fields = [message.get("exit_status"), message.get("error")]
    extra = message.get("extra")
    if isinstance(extra, dict):
        fields.append(extra.get("exit_status"))
        fields.append(extra.get("error"))
    if any(contains_overflow(field) for field in fields):
        return True
    if role_of(message) in MARKER_ROLES:
        return contains_overflow(
            _content_text(message.get("content")))
    return False


def sanitize_word(token):
    """The token if it's a plausible program name, else other."""
    if isinstance(token, str) and WORD_RE.match(token):
        return token
    return "other"


def first_word(command):
    """One sanitized word for a command string.

    Returns none for an empty or whitespace-only command
    (or one that's only environment assignments, sudo, or
    env, with no program after them), other for anything
    that doesn't reduce to a plausible program name, and
    the sanitized program name otherwise. Never returns
    more than one token, and never a token that failed
    the sanitizer.
    """
    if not isinstance(command, str):
        return "none"
    tokens = command.split()
    index = 0
    # Skip leading env assignments and bare sudo / env, in
    # any interleaving, a bounded number of times so a
    # command made only of prefixes terminates as none.
    for _ in range(len(tokens) + 1):
        if index >= len(tokens):
            return "none"
        token = tokens[index]
        if ENV_ASSIGN_RE.match(token):
            if "'" in token or '"' in token:
                # A quoted value can contain spaces, so the
                # next token might be value text. Don't
                # guess where the program starts.
                return "other"
            index += 1
            continue
        if token in ("sudo", "env"):
            index += 1
            if index < len(tokens) \
                    and tokens[index].startswith("-"):
                # Flags may take arguments; don't guess.
                return "other"
            continue
        break
    if index >= len(tokens):
        return "none"
    token = tokens[index].rstrip(";&|")
    if not token:
        return "other"
    if "/" in token:
        token = token.rsplit("/", 1)[-1].rstrip(";&|")
        if not token:
            return "other"
    return sanitize_word(token)


def command_word(message):
    """The word for one assistant message's actions.

    multi for more than one action, none for zero actions
    or a malformed single action, else the sanitized
    first word of the single action's command.
    """
    extra = message.get("extra")
    actions = extra.get("actions") if isinstance(extra, dict) \
        else None
    if not isinstance(actions, list) or not actions:
        return "none"
    if len(actions) > 1:
        return "multi"
    action = actions[0]
    if not isinstance(action, dict):
        return "none"
    return first_word(action.get("command"))


def analyze(data):
    """Top observations plus bookkeeping for one file."""
    messages = messages_of(data)
    overflow = contains_overflow(exit_status_of(data))

    cutoff = len(messages)
    if overflow:
        for index, message in enumerate(messages):
            if isinstance(message, dict) \
                    and is_overflow_marker(message):
                cutoff = index
                break

    stats = {
        "messages_before_cutoff": cutoff,
        "assistant_messages": 0,
        "non_assistant_messages": 0,
        "malformed_messages": 0,
        "opening_messages": 0,
        "observations": 0,
        "malformed_content": 0,
    }
    # (length, list index, word) per eligible observation,
    # in list order. The index is the tie breaker.
    records = []
    pending_word = None
    seen_assistant = False
    for index, message in enumerate(messages[:cutoff]):
        if not isinstance(message, dict):
            stats["malformed_messages"] += 1
            continue
        if is_assistant(message):
            stats["assistant_messages"] += 1
            seen_assistant = True
            pending_word = command_word(message)
            continue
        stats["non_assistant_messages"] += 1
        if not seen_assistant:
            stats["opening_messages"] += 1
            continue
        length, bad = content_length(message.get("content"))
        stats["malformed_content"] += bad
        stats["observations"] += 1
        records.append((length, index, pending_word))

    top = sorted(records, key=lambda r: (-r[0], r[1]))[:TOP_N]
    result = {
        "top": [(length, word) for length, _i, word in top],
        "top_indices": [i for _l, i, _w in top],
        "records": records,
    }
    result.update(stats)
    return result


def check_result(result):
    """(sorted_descending, words_sanitized, counts_consistent)."""
    top = result["top"]
    lengths = [length for length, _word in top]
    indices = result["top_indices"]
    sorted_ok = lengths == sorted(lengths, reverse=True) \
        and all(
            lengths[i] > lengths[i + 1]
            or indices[i] < indices[i + 1]
            for i in range(len(lengths) - 1))
    words_ok = all(
        word in MARKER_WORDS or WORD_RE.match(word)
        for _length, word in top)
    counts_ok = (
        result["assistant_messages"]
        + result["non_assistant_messages"]
        + result["malformed_messages"]
        == result["messages_before_cutoff"]
        and result["observations"] == len(result["records"])
        and result["opening_messages"]
        + result["observations"]
        == result["non_assistant_messages"]
        and len(top) == min(TOP_N, result["observations"])
        and sorted(
            (length for length, _i, _w in result["records"]),
            reverse=True)[:TOP_N] == lengths)
    return sorted_ok, words_ok, counts_ok


def format_line(label, result):
    if result["top"]:
        top_text = ",".join(
            f"{length}:{word}"
            for length, word in result["top"])
    else:
        top_text = "none"
    return (
        f"{label}: observations={result['observations']} "
        f"opening_messages={result['opening_messages']} "
        f"top5={top_text}")


def _yes_no(flag):
    return "yes" if flag else "no"


def format_self_check(results):
    """(line, ok) for the final self-check line."""
    sorted_ok = True
    words_ok = True
    counts_ok = True
    for result in results:
        s_ok, w_ok, c_ok = check_result(result)
        sorted_ok = sorted_ok and s_ok
        words_ok = words_ok and w_ok
        counts_ok = counts_ok and c_ok
    ok = sorted_ok and words_ok and counts_ok
    line = (
        f"self_check={'ok' if ok else 'fail'} "
        f"tasks={len(results)} "
        f"observations_total="
        f"{sum(r['observations'] for r in results)} "
        f"opening_messages_total="
        f"{sum(r['opening_messages'] for r in results)} "
        f"top5_entries={sum(len(r['top']) for r in results)} "
        f"malformed_content="
        f"{sum(r['malformed_content'] for r in results)} "
        f"sorted_descending={_yes_no(sorted_ok)} "
        f"words_sanitized={_yes_no(words_ok)} "
        f"counts_consistent={_yes_no(counts_ok)}")
    return line, ok


def expand_inputs(names):
    """Yield (label, path or None, error or None).

    Directories expand to their .json files, recursively,
    sorted. Labels are file name stems, deduplicated with
    a numeric suffix, as the sibling tools do it. Errors
    carry a plain reason only, never a path.
    """
    seen = {}
    for name in names:
        path = Path(name)
        if path.is_dir():
            files = sorted(
                p for p in path.rglob("*.json") if p.is_file())
            if not files:
                yield _label(path.name or "directory", seen), \
                    None, "no .json files in directory"
                continue
            for file_path in files:
                yield _label(file_path.stem, seen), file_path, None
        elif path.is_file():
            yield _label(path.stem, seen), path, None
        else:
            yield _label(path.stem or "input", seen), None, \
                "not a file or directory"


def _label(stem, seen):
    stem = stem.replace("\n", " ").replace("\r", " ").strip() \
        or "input"
    count = seen.get(stem, 0) + 1
    seen[stem] = count
    return stem if count == 1 else f"{stem}#{count}"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report the five biggest observations "
                    "per task with the first word of the "
                    "command that produced each, sanitized "
                    "(lengths and one word only).")
    parser.add_argument("trajectories", nargs="+",
                        help="run director(ies) or trajectory "
                             "JSON file(s)")
    args = parser.parse_args(argv)
    status = 0
    skipped = 0
    results = []
    for label, path, error in expand_inputs(args.trajectories):
        if error is not None:
            print(f"error: {label}: {error}", file=sys.stderr)
            status = 2
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            print(f"error: {label}: unreadable file",
                  file=sys.stderr)
            status = 2
            continue
        except UnicodeDecodeError:
            print(f"error: {label}: not valid UTF-8 text",
                  file=sys.stderr)
            status = 2
            continue
        try:
            data = json.loads(text)
        except ValueError:
            print(f"error: {label}: invalid JSON",
                  file=sys.stderr)
            status = 2
            continue
        try:
            result = analyze(data)
        except ValueError:
            # Valid JSON, no messages list: not a trajectory,
            # for example a receipt file in the run dir.
            # Skip it quietly and count it once at the end.
            skipped += 1
            continue
        results.append(result)
        print(format_line(label, result))
        if result["observations"] == 0:
            print(f"error: {label}: no eligible observations "
                  "found", file=sys.stderr)
            status = 2
    if skipped:
        print(f"skipped_non_trajectory_json={skipped}")
        if not results:
            print("error: no trajectory files read, "
                  "every JSON input was skipped",
                  file=sys.stderr)
            status = 2
    line, ok = format_self_check(results)
    print(line)
    if not ok:
        status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())
