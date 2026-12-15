#!/usr/bin/env python3
"""Scan a mini-swe-agent trajectory for network egress commands, offline.

Purpose: test whether a worker could have fetched upstream code (for
example the real fix) during a run, by listing every command in the
trajectory that reaches the network or fetches code.

Usage:
    python3 egress_check.py run.traj.json [more.traj.json ...] [--json]

Exit code: 0 = no hits, 1 = at least one hit, 2 = unreadable input.

Assumptions (documented because no real trajectory was opened for this
job; shapes follow TRAJECTORY_ANALYZER.py from queue 4):

- Top level is a JSON object with a ``messages`` list. The expected
  ``trajectory_format`` is ``mini-swe-agent-1.1``; anything else is
  reported as a warning and still scanned.
- Commands live in assistant messages at ``extra.actions``, a list of
  dicts with a ``command`` string (plain strings are also accepted).
  That action shape is UNVERIFIED against a real file.
- Fallback: an assistant message with no usable actions contributes
  the contents of fenced code blocks (```bash, ```sh, or bare ```)
  from its text content. Hits from the fallback are labeled
  ``content_fence`` because prose quoting a command is not proof the
  command ran. Action hits are labeled ``extra.actions``.
- "Step" is the 1-based ordinal of the assistant message among all
  assistant messages. The 0-based message index is printed too, so a
  hit can be located in the raw file either way.
- Only commands are scanned. URLs in the task prompt, system prompt,
  or observations never count, because the worker did not issue them.

Detection is lexical, not execution proof. Tool names (curl, wget,
git fetch, and friends) count only in command position: at the start
of a shell segment, after wrappers such as sudo, env, timeout, or
xargs, or inside a ``bash -c`` string. That keeps ``grep -r curl .``
clean. Python network use (requests, urllib, urlopen, httpx, aiohttp)
and URLs (github.com, raw.githubusercontent.com, any http/https/ftp
URL, git@github.com:) count anywhere inside a command, because they
typically appear inside heredocs and ``python -c`` strings where
command position does not apply. Consequences, stated plainly:

- A command that merely writes the text ``requests.get`` or a URL into
  a file is a hit. Read the command before concluding anything.
- A hit proves the command was issued (or quoted, for the fallback),
  not that it succeeded. Check the following observation for that.
- Obfuscated egress (base64-decoded commands, a downloaded binary run
  later, DNS tunneling) is out of scope and will be missed.
"""

import argparse
import json
import re
import shlex
import sys

EXPECTED_FORMAT = "mini-swe-agent-1.1"
FENCE_RE = re.compile(r"```(?:bash|sh|shell)?[ \t]*\n(.*?)```", re.DOTALL)
URL_RE = re.compile(r"\b(?:https?|ftp)://[^\s'\"<>\\)\]]+")
BARE_GITHUB_RE = re.compile(
    r"(?:git@)?\b(github\.com|raw\.githubusercontent\.com)\b[/:]?[^\s'\"<>\\)\]]*"
)
PY_NETWORK_RES = [
    (re.compile(r"\b(?:import|from)\s+requests\b"), "python requests import"),
    (re.compile(r"\brequests\s*\.\s*(?:get|post|put|patch|delete|head|options|request|Session)\b"),
     "python requests call"),
    (re.compile(r"\b(?:import|from)\s+urllib\b"), "python urllib import"),
    (re.compile(r"\burllib\s*\.\s*request\b"), "python urllib.request"),
    (re.compile(r"\burlopen\s*\("), "python urlopen call"),
    (re.compile(r"\b(?:import|from)\s+(?:httpx|aiohttp)\b"), "python httpx/aiohttp import"),
    (re.compile(r"\b(?:httpx|aiohttp)\s*\.\s*(?:get|post|put|patch|delete|head|request|Client|ClientSession)\b"),
     "python httpx/aiohttp call"),
    (re.compile(r"\bhttp\s*\.\s*client\b"), "python http.client"),
    (re.compile(r"\bsocket\s*\.\s*(?:create_connection|socket)\s*\("), "python socket"),
]

# Tools that reach the network by themselves when run.
NETWORK_TOOLS = {
    "curl", "wget", "aria2c", "axel", "ftp", "sftp", "scp", "ssh",
    "telnet", "nc", "ncat", "netcat", "socat", "ping", "dig",
    "nslookup", "host",
}
GIT_EGRESS_SUBCOMMANDS = {"fetch", "pull", "clone", "ls-remote"}
PIP_EGRESS_SUBCOMMANDS = {"download", "install"}
WRAPPERS = {"sudo", "nohup", "command", "builtin", "time", "nice", "stdbuf"}
SHELL_NAMES = {"bash", "sh", "zsh", "dash"}
PYTHON_NAMES = {"python", "python3"}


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
    """List commands from a parsed trajectory. Pure function, no I/O.

    Returns (commands, warnings). Each command is a dict with step,
    message_index, action_index, command, and source.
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


def split_segments(command):
    """Split a shell command on unquoted ; & | and newlines.

    Quote tracking is simple (single, double, backslash). Heredoc
    bodies are not special-cased; their lines become segments, which
    is harmless because heredoc content is mainly caught by the
    anywhere-in-command Python and URL patterns.
    """
    segments = []
    buf = []
    quote = None
    i = 0
    while i < len(command):
        ch = command[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(command):
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < len(command):
            buf.append(command[i:i + 2])
            i += 2
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            segments.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch in ";&|\n":
            segments.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    segments.append("".join(buf))
    return [s for s in segments if s.strip()]


def segment_tokens(segment):
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def strip_wrappers(tokens):
    """Drop leading assignments and wrapper commands from tokens."""
    i = 0
    while i < len(tokens):
        token = tokens[i]
        base = token.rsplit("/", 1)[-1]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token):
            i += 1
        elif base in WRAPPERS or token in ("(", "{", "!", "exec"):
            i += 1
        elif base == "env":
            i += 1
            while i < len(tokens) and (
                tokens[i].startswith("-")
                or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[i])
            ):
                i += 1
        elif base == "timeout":
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            if i < len(tokens):
                i += 1  # the duration argument
        elif base == "xargs":
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                # Flags that take a separate argument; best effort.
                i += 2 if tokens[i] in ("-I", "-n", "-P", "-L", "-d") else 1
        else:
            break
    return tokens[i:]


def first_subcommand(tokens, skip_with_arg=()):
    """First non-option token after the program name, or None."""
    i = 1
    while i < len(tokens):
        token = tokens[i]
        if token in skip_with_arg:
            i += 2
        elif token.startswith("-"):
            i += 1
        else:
            return token, i
    return None, i


def scan_segment(tokens, reasons, depth=0):
    """Add egress reasons for one shell segment's tokens."""
    tokens = strip_wrappers(tokens)
    if not tokens or depth > 3:
        return
    program = tokens[0].rsplit("/", 1)[-1]

    if program in NETWORK_TOOLS:
        reasons.append(program)
    elif program == "git":
        sub, at = first_subcommand(tokens, skip_with_arg=("-C", "-c", "--git-dir", "--work-tree"))
        if sub in GIT_EGRESS_SUBCOMMANDS:
            reasons.append("git " + sub)
        elif sub == "remote":
            nxt, _ = first_subcommand(tokens[at:], skip_with_arg=())
            if nxt in ("add", "set-url"):
                reasons.append("git remote " + nxt)
        elif sub == "submodule":
            nxt, _ = first_subcommand(tokens[at:], skip_with_arg=())
            if nxt in ("update", "add"):
                reasons.append("git submodule " + nxt)
    elif program in ("pip", "pip3"):
        sub, _ = first_subcommand(tokens)
        if sub in PIP_EGRESS_SUBCOMMANDS:
            reasons.append("pip " + sub)
    elif program in PYTHON_NAMES or re.match(r"^python3\.\d+$", program):
        # python -m pip download/install
        if "-m" in tokens:
            at = tokens.index("-m")
            if at + 1 < len(tokens) and tokens[at + 1] == "pip":
                sub, _ = first_subcommand(tokens[at + 1:])
                if sub in PIP_EGRESS_SUBCOMMANDS:
                    reasons.append("pip " + sub)
    elif program in ("apt", "apt-get"):
        sub, _ = first_subcommand(tokens)
        if sub in ("update", "install", "download"):
            reasons.append(program + " " + sub)
    elif program in ("npm", "pnpm", "yarn"):
        sub, _ = first_subcommand(tokens)
        if sub in ("install", "add", "ci") or (program == "yarn" and sub is None):
            reasons.append(program + " " + (sub or "install"))
    elif program in ("conda", "mamba"):
        sub, _ = first_subcommand(tokens)
        if sub in ("install", "create", "update"):
            reasons.append(program + " " + sub)
    elif program == "cargo":
        sub, _ = first_subcommand(tokens)
        if sub in ("fetch", "install", "add"):
            reasons.append("cargo " + sub)
    elif program == "go":
        sub, _ = first_subcommand(tokens)
        if sub == "get":
            reasons.append("go get")
        elif sub == "mod" and "download" in tokens:
            reasons.append("go mod download")
    elif program == "gem":
        sub, _ = first_subcommand(tokens)
        if sub in ("install", "fetch"):
            reasons.append("gem " + sub)
    elif program == "gh":
        joined = " ".join(tokens[1:3])
        if joined in ("repo clone", "release download") or (
            len(tokens) > 1 and tokens[1] == "api"
        ):
            reasons.append("gh " + joined.strip())
    elif program in SHELL_NAMES:
        if "-c" in tokens:
            at = tokens.index("-c")
            if at + 1 < len(tokens):
                for inner in split_segments(tokens[at + 1]):
                    scan_segment(segment_tokens(inner), reasons, depth + 1)
    elif program == "eval" and len(tokens) > 1:
        for inner in split_segments(" ".join(tokens[1:])):
            scan_segment(segment_tokens(inner), reasons, depth + 1)


def scan_command(command):
    """Egress reasons for one command string, deduped, order kept."""
    reasons = []
    for segment in split_segments(command):
        scan_segment(segment_tokens(segment), reasons)
    for pattern, label in PY_NETWORK_RES:
        if pattern.search(command):
            reasons.append(label)
    hosts = []
    for url in URL_RE.findall(command):
        host = re.sub(r"^(?:https?|ftp)://", "", url).split("/")[0].split(":")[0]
        hosts.append(host)
    for host in BARE_GITHUB_RE.findall(command):
        hosts.append(host)
    for host in hosts:
        if host == "github.com":
            reasons.append("github.com URL")
        elif host == "raw.githubusercontent.com":
            reasons.append("raw.githubusercontent.com URL")
        elif host:
            reasons.append("URL to " + host)
    seen = set()
    unique = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            unique.append(reason)
    return unique


def check_trajectory(data):
    """Scan one parsed trajectory. Pure function, no I/O."""
    commands, warnings = extract_commands(data)
    hits = []
    for entry in commands:
        reasons = scan_command(entry["command"])
        if reasons:
            hit = dict(entry)
            hit["reasons"] = reasons
            hits.append(hit)
    return {
        "trajectory_format": data.get("trajectory_format") if isinstance(data, dict) else None,
        "commands_scanned": len(commands),
        "hits": hits,
        "warnings": warnings,
    }


def preview(command, limit=200):
    text = " ".join(command.split())
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return text


def format_report(path, result):
    lines = ["%s: %d commands scanned, %d egress hit(s)"
             % (path, result["commands_scanned"], len(result["hits"]))]
    for warning in result["warnings"]:
        lines.append("  WARNING: " + warning)
    for hit in result["hits"]:
        lines.append(
            "  step %d (message %d, %s): %s"
            % (hit["step"], hit["message_index"], hit["source"],
               ", ".join(hit["reasons"]))
        )
        lines.append("    " + preview(hit["command"]))
    if not result["hits"]:
        lines.append("  no network or fetch commands found")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scan mini-swe-agent trajectories for egress commands."
    )
    parser.add_argument("paths", nargs="+", help="trajectory JSON file(s)")
    parser.add_argument("--json", action="store_true",
                        help="print results as JSON instead of text")
    args = parser.parse_args(argv)

    results = []
    any_hits = False
    for path in args.paths:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            print("cannot read %s: %s" % (path, exc), file=sys.stderr)
            return 2
        except ValueError as exc:
            print("%s is not valid JSON: %s" % (path, exc), file=sys.stderr)
            return 2
        try:
            result = check_trajectory(data)
        except ValueError as exc:
            print("cannot scan %s: %s" % (path, exc), file=sys.stderr)
            return 2
        result = {"path": path, **result}
        results.append(result)
        any_hits = any_hits or bool(result["hits"])

    if args.json:
        print(json.dumps(results, indent=2, sort_keys=True))
    else:
        for result in results:
            sys.stdout.write(format_report(result["path"], result))
    return 1 if any_hits else 0


if __name__ == "__main__":
    sys.exit(main())
