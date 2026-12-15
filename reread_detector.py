#!/usr/bin/env python3
"""Count repeated file reads per trajectory, counts only.

Usage:
    python3 reread_detector.py run_dir [...]
    python3 reread_detector.py run.traj.json [...]

Why: queue 21 (doc 45) asks whether the same file gets
read again inside one trajectory, which the duplicate
observation sizes in queue 19 only suggested. This tool
answers with counts and step numbers only. It never
prints a path, a command, observation content, a task
text, or a task id. A path is hashed with SHA-256 the
moment it is parsed and only the hash is kept as the
internal key; the hash itself isn't printed either,
because a hash of a guessable path can be checked by
guessing, so printing it would still leak.

Real format (doc 44, copied from top_obs_commands.py in
queue 20, which ran on real files): the top level is an
object with a "messages" list. An assistant message's
commands are in extra.actions, a list of dicts each with
a "command" value. The observation is the next
non-assistant message. The assistant and observation
mapping below is copied from that tool: role "assistant"
(case-insensitive) is an assistant message; a missing or
unknown role with an extra.actions list is assistant; an
explicit non-assistant role wins over a stray
extra.actions list. Opening messages (non-assistant
messages before the first assistant message) aren't
observations. The overflow cutoff is copied too: if
info.exit_status names ContextWindowExceededError and a
message is itself an overflow marker, that message and
everything after it are excluded. The exit string is
never printed. Defensive fallbacks for a top-level list
and for "trajectory" or "history" keys are copied as
well, so the tools agree on what a trajectory is.

What counts as a read:
  - A step is one assistant message, numbered from 1 in
    list order, counting text-only steps too, so a step
    number here means the nth assistant message before
    the cutoff. A step's reads are only counted once an
    eligible observation follows it, because doc 45
    counts observations from commands: a command with no
    observation after it produced no observation, so it
    can't be a repeated observation. Such steps aren't
    silently dropped; their read commands and extracted
    references are tallied as unobserved_read_commands
    and unobserved_read_refs and excluded from the seen
    set. If several non-assistant messages follow one
    assistant message, the step is still counted once
    (the real harness is expected to alternate).
  - Every action in a step is examined, unlike
    top_obs_commands, which can't tell which of several
    actions made one observation. Here each action is a
    command in its own right, so two actions in one step
    that read the same file count as a reread at that
    step. That's an assumption about execution order:
    actions are taken in list order.
  - A read command is a shell segment whose program,
    after stripping leading environment assignments, a
    bare sudo, env, time, command, or exec, a leading
    "!" or shell keyword (if, then, else, elif, while,
    until, do), and any directory prefix on the program
    itself, is exactly cat, head, tail, sed, or less
    (case-sensitive, as the shell is). Segments are
    split on ;, &&, ||, |, |&, &, and newlines outside
    quotes, with quotes honored, so a quoted separator
    or a path with a space in it stays one argument.
    Comments and heredoc bodies are stripped before
    parsing, so text inside them isn't mistaken for a
    command. A cd segment joined to the next segment by
    && or ; sets the directory for the rest of that one
    command string only; it isn't carried into the next
    step, because each action is assumed to start in the
    same starting directory (NOT OPENED: if the harness
    keeps a persistent shell, relative paths after a cd
    in an earlier step would be resolved against the
    wrong directory here). A cd joined by ||, |, or &
    doesn't set the directory, since the next segment
    runs when the cd failed or in a subshell. A cd
    inside parentheses doesn't leak out of them. The
    tool assumes a cd joined by && or ; succeeded; if it
    failed, later relative paths in that command are
    resolved against the intended directory anyway.
  - File arguments are the positional arguments after
    flag parsing, plus an input redirection target
    (cat < file), plus a sed -f script file and a less
    -k or -T file, which those programs also read. A
    sed in-place edit still reads its file, so it
    counts. Multiple files in one command each count,
    and the same file twice in one command counts as a
    reread. Flags are parsed per program from a known
    table: combined short flags, values attached or in
    the next token, --flag=value, head and tail old
    style -20 (and tail +20), sed -n '10,20p' file where
    the quoted script isn't a file, sed -e and -f where
    every positional is a file, less +G style options
    which aren't files, and -- to end flag parsing, so
    cat -- -n reads a file named -n. Flags after a file
    are still flags, matching GNU argument permutation,
    so a file whose name looks like a flag needs --.
  - Paths are normalized as text only; nothing on disk
    is opened or checked. ./a, a, and sub/../a are the
    same key, and cd sub && cat ../a matches a plain
    cat a. An absolute path never matches a relative
    one, because the starting directory isn't known.
    A ~/ or $HOME/ path matches only the same literal
    spelling and a cd into it, since nothing is
    expanded. After a cd to an unknown place (cd with
    no argument, cd -), relative paths match only
    within that same command string, never across
    steps; that's the conservative choice, since
    guessing they'd match would invent rereads.
  - A reread event is any reference to a key already
    seen earlier in the same trajectory. reread_steps
    lists the step of every reread event in order, with
    duplicates kept, so its length is reread_events.
    repeat_groups lists one group per repeated file,
    ordered by first reference, as first_step followed
    by > and the comma-separated reread steps, groups
    separated by semicolons. Groups carry no identity
    beyond step numbers, so two files first read at the
    same step are indistinguishable in the output; the
    counts still separate them.

What doesn't count, and the honest limits:
  - Reading through anything else isn't counted: grep,
    python, cp, a nested shell such as bash -c 'cat a',
    xargs cat, find -exec, an editor, or a tool call
    that isn't a command action. This tool measures
    only the five named programs, as doc 45 asks.
  - Nothing is expanded: globs, brace expansion, and
    variables are literal keys, so cat *.py matches only
    an identical later cat *.py, and cat $FILE never
    matches the file it would name. Symlinks, hard
    links, and case-insensitive filesystems aren't
    resolved, so two spellings of one file through a
    link count as two files. A program found through a
    directory prefix, such as ./cat, is taken to be the
    real program; a local script named cat would be
    miscounted.
  - Standard input isn't a file: a bare -, a sed script
    with no input file, a heredoc or herestring, and
    /dev/null, /dev/stdin, /dev/tty, /dev/fd paths, and
    URLs are excluded. A segment that parses cleanly
    but names no file is counted in
    no_file_read_commands, never guessed into a read.
  - Fail closed on anything ambiguous: an unknown flag,
    a flag missing its value, a non-numeric value where
    a number is required, an empty path argument, bad
    quoting, command substitution or backticks in an
    eligible segment, process substitution, or a sudo,
    env, time, or command prefix with flags before an
    eligible program (sudo -n cat a) makes the whole
    segment unparsed_read_commands with zero references
    taken from it, even if it also named a clear file.
    Partial credit would invent data. The flag tables
    are a known subset, less especially, and abbreviated
    long flags aren't accepted, so a valid but unusual
    flag lands in unparsed rather than being guessed.
    A bare numeric token right before a redirection is
    taken as a file descriptor (cat a 2>/dev/null), so
    a numeric filename in exactly that spot is missed.
  - Malformed input is tallied, not guessed: a
    non-dict message, an actions value that isn't a
    list, or an action without a usable command string
    counts in malformed_messages or malformed_actions
    and contributes no reads. Every action is assumed
    to be a command action, per the doc 44 format; a
    non-command action would land in malformed_actions.
    Observation content is never read for meaning; its
    shape is only checked the way top_obs_commands
    checks it, for the malformed_content tally.

Output, one line per task:
    label: observations=N opening_messages=N
    assistant_steps=N read_commands=N read_refs=N
    distinct_files=N repeated_files=N reread_events=N
    reread_steps=3,5 repeat_groups=2>3;4>5
    no_file_read_commands=N unparsed_read_commands=N
    unobserved_read_commands=N unobserved_read_refs=N
    malformed_actions=N
read_commands counts observed eligible segments,
including the no-file and unparsed ones. read_refs
counts extracted file references. reread_steps and
repeat_groups print none when there are no rereads.

Inputs, like the sibling tools: files and directories
can be mixed, in argument order. A directory is searched
recursively for .json files in sorted path order. The
label is the file name stem only, never a path, and
duplicate stems get a #2, #3, ... suffix. Valid JSON
with no messages list anywhere is skipped quietly with
one summary line, skipped_non_trajectory_json=N,
printed only when N is above zero, just before the
self-check line. Invalid JSON, an unreadable file, a
missing argument path, a directory with no .json files,
a trajectory with zero eligible observations, and the
case where every input was skipped and no trajectory
was read at all, all fail closed with exit code 2 and a
plain reason on stderr carrying the stem label only.
Good files still print when another file fails. A
trajectory with observations but no reads at all is a
clean zero, not a failure; that's a real answer.

Self-check: the last line is always
    self_check=ok tasks=N observations_total=N
    assistant_steps_total=N read_commands_total=N
    read_refs_total=N reread_events_total=N
    unparsed_read_commands_total=N
    malformed_actions_total=N malformed_content=N
    steps_consistent=yes counts_consistent=yes
    output_sanitized=yes
(with the counts as separate fields). It verifies, per
task, that message kinds add up, that read_refs minus
distinct_files is reread_events, that reread_steps has
one entry per reread event in nondecreasing order
within the step range, that repeat_groups has one
group per repeated file whose reread steps match
reread_steps as a multiset, that no-file plus unparsed
segments don't exceed read_commands and the segments
with references fit read_refs, and that the step and
group text is digits and separators only. If any check
fails the line says self_check=fail with the failed
field as no, and the exit code is 2. The self-check
verifies internal consistency only; bad input still
fails through the exit code and stderr even when
self_check=ok.

Exit codes: 0 = every trajectory read fine and had at
least one eligible observation (skipped non-trajectory
JSON doesn't count against this), 2 = bad input, zero
eligible observations in a trajectory, no trajectory
read at all, or a failed self-check.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import shlex
import sys
from pathlib import Path

OVERFLOW_NEEDLE = "contextwindowexceedederror"
MARKER_ROLES = {"error", "exit", "system_error"}
NON_ASSISTANT_ROLES = {
    "system", "user", "tool", "function", "environment",
    "error", "exit", "system_error",
}
READ_PROGRAMS = {"cat", "head", "tail", "sed", "less"}
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
NUMBER_RE = re.compile(r"^[+-]?\d+[bKMGTPEZY]?$")
PLAIN_NUMBER_RE = re.compile(r"^[+-]?\d+(\.\d+)?$")
HEREDOC_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
STEPS_RE = re.compile(r"^(none|\d+(,\d+)*)$")
GROUPS_RE = re.compile(r"^(none|\d+>\d+(,\d+)*(;\d+>\d+(,\d+)*)*)$")
DEVICE_PATHS = {"/dev/null", "/dev/stdin", "/dev/tty",
                "/dev/stdout", "/dev/stderr"}
SEPARATORS = {";", "&&", "||", "|", "|&", "&", ";;", ";&", ";;&"}
REDIRECTS = {">", ">>", "<", "<<", "<<<", ">&", "<&", "&>",
             "&>>", ">|", "<>"}
PREFIX_WORDS = {"sudo", "env", "time", "command", "exec"}
KEYWORDS = {"if", "then", "else", "elif", "while", "until", "do"}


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
    """The exit string or None. Copied from top_obs_commands."""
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
    """True for an assistant message, top_obs_commands' rule."""
    role = role_of(message)
    by_role = role == "assistant"
    by_extra = has_extra_actions(message) \
        and role not in NON_ASSISTANT_ROLES
    return by_role or by_extra


def content_malformed(content):
    """Malformed part count for one content value.

    Copied shape logic from top_obs_commands, which copied
    obs_size_trend, but only the malformed tally is kept
    here; lengths aren't this tool's business and content
    is never printed.
    """
    if content is None or isinstance(content, str):
        return 0
    if isinstance(content, list):
        return sum(_part_malformed(part) for part in content)
    if isinstance(content, dict):
        return _part_malformed(content)
    return 1


def _part_malformed(part):
    if part is None or isinstance(part, str):
        return 0
    if isinstance(part, list):
        return sum(_part_malformed(sub) for sub in part)
    if isinstance(part, dict):
        for key in ("text", "content"):
            if key in part:
                value = part[key]
                if isinstance(value, (str, list, dict)):
                    return content_malformed(value)
                return 0 if value is None else 1
        return 1
    return 1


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

    Copied from top_obs_commands: an exit_status or error
    field naming the error, or an error-style role whose
    content names it. Tool output mentioning the name
    doesn't qualify.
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


def _prepare(command):
    """Command text with comments and heredoc bodies removed.

    Newlines outside quotes become ; so each line is its
    own segment, a backslash-newline is a continuation,
    and a # at the start of a word starts a comment that
    runs to the newline. A heredoc body, the lines after
    a <<WORD up to the WORD line, is dropped so body text
    isn't parsed as commands. Quotes are tracked so none
    of this fires inside a quoted string. The result is
    only ever tokenized, never printed.
    """
    out = []
    heredocs = []
    quote = None
    index = 0
    size = len(command)
    while index < size:
        ch = command[index]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and quote == '"' and index + 1 < size:
                out.append(command[index + 1])
                index += 2
                continue
            if ch == quote:
                quote = None
            index += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            index += 1
            continue
        if ch == "\\":
            if index + 1 < size and command[index + 1] in "\r\n":
                # Line continuation: swallow the newline.
                index += 2
                if command[index - 1] == "\r" and index < size \
                        and command[index] == "\n":
                    index += 1
                out.append(" ")
                continue
            out.append(ch)
            if index + 1 < size:
                out.append(command[index + 1])
                index += 2
            else:
                index += 1
            continue
        if ch == "#" and (not out or out[-1] in " \t;&|()"):
            while index < size and command[index] not in "\r\n":
                index += 1
            continue
        if ch in "\r\n":
            if ch == "\r" and index + 1 < size \
                    and command[index + 1] == "\n":
                index += 1
            index += 1
            out.append(";")
            # Drop each queued heredoc body in turn.
            while heredocs:
                delimiter, strip_tabs = heredocs.pop(0)
                while index < size:
                    end = command.find("\n", index)
                    if end == -1:
                        line = command[index:]
                        index = size
                    else:
                        line = command[index:end]
                        index = end + 1
                    check = line.rstrip("\r")
                    if strip_tabs:
                        check = check.lstrip("\t")
                    if check == delimiter:
                        break
            continue
        if command.startswith("<<", index) \
                and not command.startswith("<<<", index):
            end, delimiter, strip_tabs = _heredoc_at(command, index)
            if delimiter is not None:
                heredocs.append((delimiter, strip_tabs))
                out.append(command[index:end])
                index = end
                continue
            out.append("<<")
            index += 2
            continue
        out.append(ch)
        index += 1
    return "".join(out)


def _heredoc_at(command, index):
    """(end, delimiter, strip_tabs) for a << at index.

    The delimiter is None when what follows isn't a plain
    heredoc word, for example an arithmetic shift, in
    which case nothing is treated as a heredoc.
    """
    pos = index + 2
    strip_tabs = False
    if pos < len(command) and command[pos] == "-":
        strip_tabs = True
        pos += 1
    while pos < len(command) and command[pos] in " \t":
        pos += 1
    quote = None
    if pos < len(command) and command[pos] in ("'", '"'):
        quote = command[pos]
        pos += 1
    match = HEREDOC_WORD_RE.match(command, pos)
    if match is None:
        return index + 2, None, False
    pos = match.end()
    if quote is not None:
        if pos < len(command) and command[pos] == quote:
            pos += 1
        else:
            return index + 2, None, False
    return pos, match.group(0), strip_tabs


OPERATORS = (";;&", "&>>", "<<<", ";;", ";&", "&&", "||",
             "|&", ">&", "<&", "&>", ">>", "<<", "<(", ">(",
             ">|", "<>", ";", "&", "|", "<", ">", "(", ")")


def _split_punctuation(tokens):
    """Split glued operator tokens such as ); or &&( apart.

    The tokenizer groups a run of punctuation into one
    token, so (cat a); cat b would otherwise hide the
    closing parenthesis and the semicolon inside a single
    argument. A token made only of operator characters is
    split greedily into known operators; anything else is
    left alone.
    """
    split = []
    for token in tokens:
        if len(token) > 1 and all(ch in ";&|<>()"
                                  for ch in token) \
                and token not in OPERATORS:
            rest = token
            while rest:
                for operator in OPERATORS:
                    if rest.startswith(operator):
                        split.append(operator)
                        rest = rest[len(operator):]
                        break
                else:
                    split.append(rest)
                    break
        else:
            split.append(token)
    return split


def _segments(command):
    """Split a command into shell segments, or None.

    Returns a list of (separator_before, depth, tokens,
    unsupported) or None when the quoting is malformed.
    Separator_before is the operator joining this segment
    to the previous one, ignoring parentheses. Depth is
    the parenthesis depth at the segment's first token.
    Unsupported marks a segment that ends in a bare $
    right before a (, which is command substitution the
    tokenizer split apart; the caller refuses it rather
    than guess.
    """
    lexer = shlex.shlex(_prepare(command), posix=True,
                        punctuation_chars=";&|<>()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = _split_punctuation(list(lexer))
    except ValueError:
        return None
    segments = []
    current = []
    separator = None
    next_separator = None
    depth = 0
    current_depth = 0

    def flush(unsupported=False):
        nonlocal current, separator
        if current:
            segments.append((separator, current_depth,
                             current, unsupported))
        current = []
        separator = None

    for token in tokens:
        if token == "(":
            unsupported = bool(current) \
                and current[-1].endswith("$")
            flush(unsupported)
            depth += 1
            continue
        if token == ")":
            flush()
            depth = max(0, depth - 1)
            continue
        if token in SEPARATORS:
            flush()
            next_separator = token
            continue
        if not current:
            separator = next_separator
            next_separator = None
            current_depth = depth
        current.append(token)
    flush()
    return segments


def _basename(token):
    return token.rsplit("/", 1)[-1]


def _hash_key(key_text):
    """SHA-256 of a normalized path key. Never printed."""
    return hashlib.sha256(
        key_text.encode("utf-8", "surrogatepass")).hexdigest()


def _path_key(path, cwd, command_seq):
    """Internal key text for one path, or None if excluded.

    cwd is a (kind, value) pair: root for the unknown
    starting directory, rel or abs or literal for a cd
    target that can be joined textually, unknown for a cd
    whose target can't be known. Excluded paths are
    standard input, devices, and URLs. The key text is
    hashed by the caller and never printed.
    """
    if path == "-" or path in DEVICE_PATHS \
            or path.startswith("/dev/fd/") \
            or path.startswith("/proc/self/fd/") \
            or "://" in path:
        return None
    if path.startswith("/"):
        return "abs:" + posixpath.normpath("/" + path.lstrip("/"))
    if path == "~" or path.startswith("~/") \
            or path.startswith("$"):
        return "literal:" + posixpath.normpath(path)
    kind, value = cwd
    if kind == "root":
        return "rel:" + posixpath.normpath(path)
    if kind == "unknown":
        return f"unknown:{command_seq}:" \
            + posixpath.normpath(path)
    joined = posixpath.normpath(posixpath.join(value, path))
    return f"{kind}:{joined}"


def _cd_candidate(args, cwd, command_seq):
    """The cwd a cd segment would set, as a (kind, value)."""
    positional = []
    end_flags = False
    for token in args:
        if not end_flags and token == "--":
            end_flags = True
        elif not end_flags and token.startswith("-") \
                and token != "-":
            if token.strip("-") not in ("L", "P", "e", "@",
                                         "Le", "Pe"):
                return ("unknown", str(command_seq))
        else:
            positional.append(token)
    if len(positional) != 1:
        # No argument or cd - goes somewhere unknown, and
        # extra arguments are an error; don't guess.
        return ("unknown", str(command_seq))
    target = positional[0]
    if target == "-":
        return ("unknown", str(command_seq))
    if target.startswith("/"):
        return ("abs", posixpath.normpath(
            "/" + target.lstrip("/")))
    if target == "~" or target.startswith("~/") \
            or target.startswith("$"):
        return ("literal", posixpath.normpath(target))
    kind, value = cwd
    if kind == "root":
        return ("rel", posixpath.normpath(target))
    if kind == "unknown":
        return ("unknown", str(command_seq))
    return (kind, posixpath.normpath(
        posixpath.join(value, target)))


def _extract_redirects(args):
    """(kept_args, input_paths) or None if malformed.

    An input redirection target is a file the program
    reads. Output, heredoc, herestring, and descriptor
    duplication targets aren't. A bare numeric token
    right before a redirection is taken as a descriptor
    number, so cat a 2>/dev/null doesn't invent a file
    named 2; a numeric filename in exactly that spot is
    the documented cost. Process substitution makes the
    whole segment unsupported.
    """
    kept = []
    inputs = []
    index = 0
    while index < len(args):
        token = args[index]
        if token in ("<(", ">("):
            return None
        if token in REDIRECTS:
            if index + 1 >= len(args):
                return None
            target = args[index + 1]
            if kept and kept[-1].isdigit():
                kept.pop()
            if token in ("<", "<>"):
                inputs.append(target)
            index += 2
            continue
        kept.append(token)
        index += 1
    return kept, inputs


def _long_flag(token):
    """(name, value_or_None) for a --flag or --flag=value."""
    body = token[2:]
    if "=" in body:
        name, value = body.split("=", 1)
        return name, value
    return body, None


def _parse_simple(args, bool_short, bool_long):
    """Positional args for a boolean-flags-only program.

    Returns the positional list, or None for an unknown
    flag, which the caller treats as unparsed.
    """
    positional = []
    end_flags = False
    for token in args:
        if not end_flags and token == "--":
            end_flags = True
        elif not end_flags and token.startswith("--") \
                and len(token) > 2:
            name, value = _long_flag(token)
            if name not in bool_long or value is not None:
                return None
        elif not end_flags and token.startswith("-") \
                and token != "-":
            if any(ch not in bool_short for ch in token[1:]):
                return None
        else:
            positional.append(token)
    return positional


def _parse_head_tail(args, program):
    """Positional args for head or tail, or None."""
    if program == "head":
        bool_short = "qvz"
        bool_long = {"quiet", "silent", "verbose",
                     "zero-terminated"}
        value_long = {"lines", "bytes"}
        optional_long = set()
    else:
        bool_short = "fFqvz"
        bool_long = {"quiet", "silent", "verbose",
                     "zero-terminated", "retry"}
        value_long = {"lines", "bytes", "max-unchanged-stats",
                      "pid", "sleep-interval"}
        optional_long = {"follow"}
    value_short = "ncs" if program == "tail" else "nc"
    positional = []
    end_flags = False
    index = 0
    while index < len(args):
        token = args[index]
        index += 1
        if not end_flags and token == "--":
            end_flags = True
            continue
        if not end_flags and program == "tail" \
                and re.match(r"^\+\d+[fFqvz]*$", token):
            continue
        if not end_flags and token.startswith("--") \
                and len(token) > 2:
            name, value = _long_flag(token)
            if name in bool_long:
                if value is not None:
                    return None
            elif name in optional_long:
                pass
            elif name in value_long:
                if value is None:
                    if index >= len(args):
                        return None
                    value = args[index]
                    index += 1
                pattern = NUMBER_RE if name in ("lines", "bytes") \
                    else PLAIN_NUMBER_RE
                if not pattern.match(value):
                    return None
            else:
                return None
            continue
        if not end_flags and token.startswith("-") \
                and token != "-":
            cluster = token[1:]
            pos = 0
            while pos < len(cluster):
                ch = cluster[pos]
                if ch in bool_short:
                    pos += 1
                    continue
                if ch in value_short:
                    value = cluster[pos + 1:]
                    if not value:
                        if index >= len(args):
                            return None
                        value = args[index]
                        index += 1
                    pattern = PLAIN_NUMBER_RE if ch == "s" \
                        else NUMBER_RE
                    if not pattern.match(value):
                        return None
                    pos = len(cluster)
                    continue
                if ch.isdigit() and pos == 0:
                    # Old style -20, maybe with boolean
                    # flags after the number.
                    match = re.match(r"^(\d+)(.*)$", cluster)
                    rest = match.group(2)
                    if any(c not in bool_short for c in rest):
                        return None
                    pos = len(cluster)
                    continue
                return None
            continue
        positional.append(token)
    return positional


def _parse_less(args):
    """(positional, extra_file_paths) for less, or None.

    The flag table is a known subset; an unknown flag is
    unparsed rather than guessed. A -k or -T value names
    a file less reads, so it comes back as an extra
    reference. A -o or -O value is a log less writes and
    a -p value is a pattern; neither is a read.
    """
    bool_short = "aBcCdeEfFgGiIJKLmMnNqQrRSsuUwWXZ~"
    value_short = "bDhjkoOptPTxyz"
    numeric_short = "bhjxyz"
    bool_long = {"line-numbers", "LONG-PROMPT",
                 "RAW-CONTROL-CHARS", "chop-long-lines",
                 "ignore-case", "IGNORE-CASE",
                 "quit-if-one-screen", "no-init",
                 "squeeze-blank-lines", "tilde"}
    value_long = {"jump-target", "pattern", "window", "tabs"}
    positional = []
    extra = []
    end_flags = False
    index = 0
    while index < len(args):
        token = args[index]
        index += 1
        if not end_flags and token == "--":
            end_flags = True
            continue
        if not end_flags and token.startswith("+") \
                and len(token) > 1:
            # A +command or +/pattern option, not a file.
            continue
        if not end_flags and token.startswith("--") \
                and len(token) > 2:
            name, value = _long_flag(token)
            if name in bool_long:
                if value is not None:
                    return None
            elif name in value_long:
                if value is None:
                    if index >= len(args):
                        return None
                    value = args[index]
                    index += 1
                if name != "pattern" \
                        and not PLAIN_NUMBER_RE.match(value):
                    return None
            else:
                return None
            continue
        if not end_flags and token.startswith("-") \
                and token != "-":
            cluster = token[1:]
            pos = 0
            while pos < len(cluster):
                ch = cluster[pos]
                if ch in bool_short:
                    pos += 1
                    continue
                if ch in value_short:
                    value = cluster[pos + 1:]
                    if not value:
                        if index >= len(args):
                            return None
                        value = args[index]
                        index += 1
                    if ch in numeric_short \
                            and not PLAIN_NUMBER_RE.match(value):
                        return None
                    if ch in "kT":
                        extra.append(value)
                    pos = len(cluster)
                    continue
                return None
            continue
        positional.append(token)
    return positional, extra


def _parse_sed(args):
    """(positional, script_paths, script_given) or None.

    A -f value is a script file sed reads. When no -e or
    -f script is given, the first positional is the
    script and isn't a file; the caller applies that
    rule. An -i suffix rides on the flag itself and the
    next token is still the script.
    """
    bool_short = "nErsuzb"
    bool_long = {"quiet", "silent", "regexp-extended",
                 "separate", "unbuffered", "null-data",
                 "posix", "sandbox", "binary", "debug",
                 "follow-symlinks"}
    value_long = {"expression", "file", "line-length"}
    positional = []
    script_paths = []
    script_given = False
    end_flags = False
    index = 0
    while index < len(args):
        token = args[index]
        index += 1
        if not end_flags and token == "--":
            end_flags = True
            continue
        if not end_flags and token.startswith("--") \
                and len(token) > 2:
            name, value = _long_flag(token)
            if name in bool_long:
                if value is not None:
                    return None
            elif name == "in-place":
                pass
            elif name in value_long:
                if value is None:
                    if index >= len(args):
                        return None
                    value = args[index]
                    index += 1
                if name == "line-length" \
                        and not PLAIN_NUMBER_RE.match(value):
                    return None
                if name == "file":
                    script_paths.append(value)
                if name in ("expression", "file"):
                    script_given = True
            else:
                return None
            continue
        if not end_flags and token.startswith("-") \
                and token != "-":
            cluster = token[1:]
            pos = 0
            while pos < len(cluster):
                ch = cluster[pos]
                if ch in bool_short:
                    pos += 1
                    continue
                if ch == "i":
                    # The rest of the cluster, if any, is
                    # the backup suffix, not more flags.
                    pos = len(cluster)
                    continue
                if ch in "efl":
                    value = cluster[pos + 1:]
                    if not value:
                        if index >= len(args):
                            return None
                        value = args[index]
                        index += 1
                    if ch == "l" \
                            and not PLAIN_NUMBER_RE.match(value):
                        return None
                    if ch == "f":
                        script_paths.append(value)
                    if ch in "ef":
                        script_given = True
                    pos = len(cluster)
                    continue
                return None
            continue
        positional.append(token)
    return positional, script_paths, script_given


def _segment_reads(tokens, unsupported, cwd, command_seq):
    """(kind, hashed_refs, cd_candidate) for one segment.

    Kind is ignore for a segment that isn't a read
    command, read when references were extracted, no_file
    when an eligible program parsed cleanly but named no
    file, and unparsed when an eligible or apparently
    eligible segment couldn't be parsed without guessing.
    cd_candidate is set only for a cd segment.
    """
    tokens = list(tokens)
    brace = False
    if tokens and tokens[0] == "{":
        brace = True
        tokens.pop(0)
    if brace and tokens and tokens[-1] == "}":
        tokens.pop()
    # Strip shell keywords, negation, environment
    # assignments, and bare prefix words, in any order a
    # shell would accept them.
    while tokens:
        token = tokens[0]
        if token in KEYWORDS or token == "!":
            tokens.pop(0)
            continue
        if ENV_ASSIGN_RE.match(token):
            tokens.pop(0)
            continue
        if token in PREFIX_WORDS:
            tokens.pop(0)
            if tokens and tokens[0].startswith("-") \
                    and tokens[0] != "-":
                # Flags may take arguments, so where the
                # program starts can't be known. Refuse
                # only when an eligible program appears to
                # follow; otherwise it isn't this tool's
                # segment at all.
                if any(_basename(t) in READ_PROGRAMS
                       for t in tokens):
                    return "unparsed", [], None
                return "ignore", [], None
            continue
        break
    if not tokens:
        return "ignore", [], None
    program = _basename(tokens[0])
    args = tokens[1:]
    if program == "cd":
        extracted = _extract_redirects(args)
        if extracted is None:
            return "ignore", [], ("unknown", str(command_seq))
        kept, _inputs = extracted
        return "ignore", [], _cd_candidate(kept, cwd,
                                           command_seq)
    if program not in READ_PROGRAMS:
        return "ignore", [], None
    if unsupported or any("`" in t or "$(" in t for t in args):
        return "unparsed", [], None
    extracted = _extract_redirects(args)
    if extracted is None:
        return "unparsed", [], None
    args, input_paths = extracted
    # Help and version output ignores file arguments.
    before_dashdash = []
    for token in args:
        if token == "--":
            break
        before_dashdash.append(token)
    if "--help" in before_dashdash \
            or "--version" in before_dashdash:
        return "no_file", [], None
    if program == "cat":
        positional = _parse_simple(
            args, "AbeEnstTuv",
            {"show-all", "number-nonblank", "show-ends",
             "number", "squeeze-blank", "show-tabs",
             "show-nonprinting"})
        if positional is None:
            return "unparsed", [], None
        paths = positional + input_paths
    elif program in ("head", "tail"):
        positional = _parse_head_tail(args, program)
        if positional is None:
            return "unparsed", [], None
        paths = positional + input_paths
    elif program == "less":
        parsed = _parse_less(args)
        if parsed is None:
            return "unparsed", [], None
        positional, extra = parsed
        paths = positional + extra + input_paths
    else:
        parsed = _parse_sed(args)
        if parsed is None:
            return "unparsed", [], None
        positional, script_paths, script_given = parsed
        if script_given:
            paths = positional + script_paths + input_paths
        elif positional:
            paths = positional[1:] + script_paths + input_paths
        elif input_paths:
            # Input with no script at all isn't a clean
            # read; sed would refuse before reading.
            return "unparsed", [], None
        else:
            paths = []
    if any(path == "" for path in paths):
        return "unparsed", [], None
    refs = []
    for path in paths:
        key = _path_key(path, cwd, command_seq)
        if key is not None:
            refs.append(_hash_key(key))
    if not refs:
        return "no_file", [], None
    return "read", refs, None


def parse_command(command, command_seq):
    """Read tallies for one command string.

    Returns a dict with read_commands, refs (hashed keys
    in order), no_file, and unparsed counts. A command
    whose quoting is malformed can't be segmented; it
    counts as one unparsed read command only when its
    first whitespace token looks like an eligible
    program, and is otherwise ignored, since nothing
    about it can be known without guessing. The command
    text itself is never kept or printed.
    """
    result = {"read_commands": 0, "refs": [], "no_file": 0,
              "unparsed": 0}
    segments = _segments(command)
    if segments is None:
        first = command.split(None, 1)
        if first and _basename(first[0].rstrip(";&|")) \
                in READ_PROGRAMS:
            result["read_commands"] = 1
            result["unparsed"] = 1
        return result
    cwd_by_depth = {0: ("root", ".")}
    pending_cd = None
    for separator, depth, tokens, unsupported in segments:
        if pending_cd is not None:
            cd_depth, candidate = pending_cd
            if separator in ("&&", ";") and depth >= cd_depth:
                # The cd holds at its own depth and inside
                # any parentheses opened after it, so the
                # outer directory survives the subshell.
                cwd_by_depth[cd_depth] = candidate
                cwd_by_depth[depth] = candidate
            pending_cd = None
        if depth not in cwd_by_depth:
            lower = [d for d in cwd_by_depth if d < depth]
            cwd_by_depth[depth] = cwd_by_depth[max(lower)] \
                if lower else ("root", ".")
        # Leaving parentheses restores the outer directory.
        for known in [d for d in cwd_by_depth if d > depth]:
            del cwd_by_depth[known]
        kind, refs, cd_candidate = _segment_reads(
            tokens, unsupported, cwd_by_depth[depth],
            command_seq)
        if cd_candidate is not None:
            pending_cd = (depth, cd_candidate)
        if kind == "ignore":
            continue
        result["read_commands"] += 1
        result["refs"].extend(refs)
        if kind == "no_file":
            result["no_file"] += 1
        elif kind == "unparsed":
            result["unparsed"] += 1
    return result


def _step_reads(message, command_seq_start):
    """Read tallies plus malformed count for one step.

    Actions are taken in list order, each with its own
    command sequence number so an unknown-directory key
    can match only inside its own command string.
    """
    totals = {"read_commands": 0, "refs": [], "no_file": 0,
              "unparsed": 0, "malformed_actions": 0}
    extra = message.get("extra")
    if not isinstance(extra, dict) or "actions" not in extra:
        return totals
    actions = extra.get("actions")
    if not isinstance(actions, list):
        totals["malformed_actions"] += 1
        return totals
    for offset, action in enumerate(actions):
        if not isinstance(action, dict):
            totals["malformed_actions"] += 1
            continue
        command = action.get("command")
        if not isinstance(command, str) or not command.strip():
            totals["malformed_actions"] += 1
            continue
        parsed = parse_command(command,
                               command_seq_start + offset)
        totals["read_commands"] += parsed["read_commands"]
        totals["refs"].extend(parsed["refs"])
        totals["no_file"] += parsed["no_file"]
        totals["unparsed"] += parsed["unparsed"]
    return totals


def analyze(data):
    """Reread tallies plus bookkeeping for one file."""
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
        "malformed_actions": 0,
        "read_commands": 0,
        "no_file_read_commands": 0,
        "unparsed_read_commands": 0,
        "unobserved_read_commands": 0,
        "unobserved_read_refs": 0,
    }
    seen = {}
    reread_steps = []
    ref_seq = 0
    command_seq = 0
    pending = None
    seen_assistant = False

    def drop_pending():
        if pending is not None and not pending["observed"]:
            stats["unobserved_read_commands"] += \
                pending["read_commands"]
            stats["unobserved_read_refs"] += len(pending["refs"])

    for message in messages[:cutoff]:
        if not isinstance(message, dict):
            stats["malformed_messages"] += 1
            continue
        if is_assistant(message):
            drop_pending()
            stats["assistant_messages"] += 1
            seen_assistant = True
            step = stats["assistant_messages"]
            totals = _step_reads(message, command_seq)
            extra = message.get("extra")
            actions = extra.get("actions") \
                if isinstance(extra, dict) else None
            command_seq += len(actions) \
                if isinstance(actions, list) else 1
            stats["malformed_actions"] += \
                totals["malformed_actions"]
            pending = {"step": step, "observed": False,
                       "read_commands": totals["read_commands"],
                       "refs": totals["refs"],
                       "no_file": totals["no_file"],
                       "unparsed": totals["unparsed"]}
            continue
        stats["non_assistant_messages"] += 1
        if not seen_assistant:
            stats["opening_messages"] += 1
            continue
        stats["malformed_content"] += content_malformed(
            message.get("content"))
        stats["observations"] += 1
        if pending is not None and not pending["observed"]:
            pending["observed"] = True
            stats["read_commands"] += pending["read_commands"]
            stats["no_file_read_commands"] += pending["no_file"]
            stats["unparsed_read_commands"] += \
                pending["unparsed"]
            for key in pending["refs"]:
                ref_seq += 1
                entry = seen.get(key)
                if entry is None:
                    seen[key] = {"first_step": pending["step"],
                                 "first_seq": ref_seq,
                                 "repeat_steps": []}
                else:
                    entry["repeat_steps"].append(pending["step"])
                    reread_steps.append(pending["step"])
    drop_pending()

    repeated = [entry for entry in seen.values()
                if entry["repeat_steps"]]
    repeated.sort(key=lambda entry: entry["first_seq"])
    result = {
        "assistant_steps": stats["assistant_messages"],
        "read_refs": ref_seq,
        "distinct_files": len(seen),
        "repeated_files": len(repeated),
        "reread_events": len(reread_steps),
        "reread_steps": reread_steps,
        "repeat_groups": [
            (entry["first_step"], list(entry["repeat_steps"]))
            for entry in repeated],
    }
    result.update(stats)
    return result


def _steps_text(result):
    if not result["reread_steps"]:
        return "none"
    return ",".join(str(step) for step in result["reread_steps"])


def _groups_text(result):
    if not result["repeat_groups"]:
        return "none"
    return ";".join(
        f"{first}>" + ",".join(str(step) for step in repeats)
        for first, repeats in result["repeat_groups"])


def check_result(result):
    """(steps_consistent, counts_consistent, output_sanitized)."""
    steps = result["reread_steps"]
    groups = result["repeat_groups"]
    group_repeats = [step for _first, repeats in groups
                     for step in repeats]
    steps_ok = (
        len(steps) == result["reread_events"]
        and steps == sorted(steps)
        and all(1 <= step <= result["assistant_steps"]
                for step in steps)
        and len(groups) == result["repeated_files"]
        and sorted(group_repeats) == sorted(steps)
        and all(repeats and repeats == sorted(repeats)
                and first <= repeats[0]
                for first, repeats in groups)
        and [first for first, _r in groups]
        == sorted(first for first, _r in groups))
    with_refs = result["read_commands"] \
        - result["no_file_read_commands"] \
        - result["unparsed_read_commands"]
    counts_ok = (
        result["assistant_messages"]
        + result["non_assistant_messages"]
        + result["malformed_messages"]
        == result["messages_before_cutoff"]
        and result["opening_messages"] + result["observations"]
        == result["non_assistant_messages"]
        and result["assistant_steps"]
        == result["assistant_messages"]
        and result["read_refs"] - result["distinct_files"]
        == result["reread_events"]
        and result["repeated_files"] <= result["distinct_files"]
        <= result["read_refs"]
        and with_refs >= 0
        and (with_refs == 0) == (result["read_refs"] == 0)
        and with_refs <= result["read_refs"])
    sanitized_ok = bool(STEPS_RE.match(_steps_text(result))) \
        and bool(GROUPS_RE.match(_groups_text(result)))
    return steps_ok, counts_ok, sanitized_ok


def format_line(label, result):
    return (
        f"{label}: observations={result['observations']} "
        f"opening_messages={result['opening_messages']} "
        f"assistant_steps={result['assistant_steps']} "
        f"read_commands={result['read_commands']} "
        f"read_refs={result['read_refs']} "
        f"distinct_files={result['distinct_files']} "
        f"repeated_files={result['repeated_files']} "
        f"reread_events={result['reread_events']} "
        f"reread_steps={_steps_text(result)} "
        f"repeat_groups={_groups_text(result)} "
        f"no_file_read_commands="
        f"{result['no_file_read_commands']} "
        f"unparsed_read_commands="
        f"{result['unparsed_read_commands']} "
        f"unobserved_read_commands="
        f"{result['unobserved_read_commands']} "
        f"unobserved_read_refs={result['unobserved_read_refs']} "
        f"malformed_actions={result['malformed_actions']}")


def _yes_no(flag):
    return "yes" if flag else "no"


def format_self_check(results):
    """(line, ok) for the final self-check line."""
    steps_ok = True
    counts_ok = True
    sanitized_ok = True
    for result in results:
        s_ok, c_ok, o_ok = check_result(result)
        steps_ok = steps_ok and s_ok
        counts_ok = counts_ok and c_ok
        sanitized_ok = sanitized_ok and o_ok
    ok = steps_ok and counts_ok and sanitized_ok
    line = (
        f"self_check={'ok' if ok else 'fail'} "
        f"tasks={len(results)} "
        f"observations_total="
        f"{sum(r['observations'] for r in results)} "
        f"assistant_steps_total="
        f"{sum(r['assistant_steps'] for r in results)} "
        f"read_commands_total="
        f"{sum(r['read_commands'] for r in results)} "
        f"read_refs_total={sum(r['read_refs'] for r in results)} "
        f"reread_events_total="
        f"{sum(r['reread_events'] for r in results)} "
        f"unparsed_read_commands_total="
        f"{sum(r['unparsed_read_commands'] for r in results)} "
        f"malformed_actions_total="
        f"{sum(r['malformed_actions'] for r in results)} "
        f"malformed_content="
        f"{sum(r['malformed_content'] for r in results)} "
        f"steps_consistent={_yes_no(steps_ok)} "
        f"counts_consistent={_yes_no(counts_ok)} "
        f"output_sanitized={_yes_no(sanitized_ok)}")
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
        description="Count repeated file reads per "
                    "trajectory from cat, head, tail, sed, "
                    "and less commands (counts and step "
                    "numbers only, never paths).")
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
            # Valid JSON, no messages list: not a
            # trajectory, for example a receipt file in the
            # run dir. Skip it quietly and count it once at
            # the end.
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
