#!/usr/bin/env python3
"""command_gate: classify a proposed shell command before it runs.

Pure function plus CLI that sits between a model and the shell. It never
executes anything and never touches the filesystem; it only reads the
command string and the edit/test file lists it is handed.

API
---
    classify(command, edit_files, test_files, repo_root=".") -> Classification

Classification is a small frozen dataclass with fields ``kind`` (one of the
class constants below) and ``reason`` (a short human readable string). It
also unpacks like a tuple: ``kind, reason = classify(...)`` and has an
``allowed`` property.

Classes
-------
EXPLORE        ls/pwd/find/tree, reading files that are neither edit nor
               test files, anything outside the repo. The caller answers
               these with a fixed message instead of running them.
READ_EDIT      reading an edit file or a test file. Allowed.
EDIT           writing to an edit file by a recognized pattern. Allowed.
EDIT_FORBIDDEN writing to a test file or any file not on the edit list.
               Blocked; the reason names the file.
RUN_TESTS      a recognized test runner invocation. Allowed.
SUBMIT         SUBMIT_TOKEN appearing in an echo. Allowed.
UNKNOWN        anything else. Never guessed allowed; fail closed.

Compound commands (&&, ||, ;, pipes, &, newlines, cd prefixes) are split
into parts, each part is classified, and the whole command takes the
strictest class: EDIT_FORBIDDEN > UNKNOWN > EXPLORE > EDIT > RUN_TESTS >
READ_EDIT > SUBMIT. (The spec fixes the first three; the order among the
allowed classes is this module's choice, so that an edit bundled with a
submit token still surfaces as EDIT.)

Paths are compared after resolving "./", "cd" prefixes and repo-relative
forms against ``repo_root``. Pass an absolute ``repo_root`` so absolute
paths inside the repo can be recognized; with the default "." every
absolute path is treated as outside the repo unless it exactly matches an
absolute path given in the edit/test lists.

CLI
---
    python3 command_gate.py --edit src/a.js --test tests/a.test.js \
        [--repo-root /path/to/repo] [--json] -- "cat src/a.js"

--edit and --test are repeatable. --command "..." is an alternative to the
positional command. Output is "CLASS: reason" (or a JSON object with
--json). Exit codes: 0 allowed (READ_EDIT, EDIT, RUN_TESTS, SUBMIT),
2 EXPLORE, 3 EDIT_FORBIDDEN, 4 UNKNOWN, 64 usage error.

Known limits (honest list)
--------------------------
This is not a real shell parser. It handles quotes, escapes, separators,
redirects and heredocs conservatively, and anything it cannot parse is
UNKNOWN, but a determined adversary with exotic shell syntax is out of
scope; the gate is a seatbelt for a cooperating model, not a sandbox.
Symlinks are not resolved (no filesystem access), so a symlink inside the
repo pointing outside it is not detected. ``patch``/``git apply`` are
classified EDIT per spec without inspecting the patch contents, so a patch
that touches test files would not be caught here. Variable expansion,
command substitution, subshells and wrappers (bash -c, xargs, env, sudo)
are UNKNOWN. Writing through a tool whose pattern is not recognized is
UNKNOWN even when the target is an edit file.
"""

import argparse
import fnmatch
import json
import posixpath
import re
import sys
from dataclasses import dataclass, field

SUBMIT_TOKEN = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"

EXPLORE = "EXPLORE"
READ_EDIT = "READ_EDIT"
EDIT = "EDIT"
EDIT_FORBIDDEN = "EDIT_FORBIDDEN"
RUN_TESTS = "RUN_TESTS"
SUBMIT = "SUBMIT"
UNKNOWN = "UNKNOWN"

ALLOWED = frozenset({READ_EDIT, EDIT, RUN_TESTS, SUBMIT})

# Higher wins. NEUTRAL is internal only (cd prefixes, stdin readers in a
# pipeline) and never surfaces as a final class.
_NEUTRAL = "NEUTRAL"
_PRIORITY = {
    _NEUTRAL: -1,
    SUBMIT: 0,
    READ_EDIT: 1,
    RUN_TESTS: 2,
    EDIT: 3,
    EXPLORE: 4,
    UNKNOWN: 5,
    EDIT_FORBIDDEN: 6,
}

EXIT_CODES = {EXPLORE: 2, EDIT_FORBIDDEN: 3, UNKNOWN: 4}


@dataclass(frozen=True)
class Classification:
    """Result of classify(): a class name plus a short reason."""

    kind: str
    reason: str

    @property
    def cls(self):
        return self.kind

    @property
    def allowed(self):
        return self.kind in ALLOWED

    def __iter__(self):
        yield self.kind
        yield self.reason

    def __str__(self):
        return "%s: %s" % (self.kind, self.reason)


def _combine(components):
    """Pick the strictest (kind, reason) from a list of components."""
    real = [(k, r) for (k, r) in components if k != _NEUTRAL]
    if not real:
        if components:
            # Only neutral parts, e.g. echo piped into grep: fixed text
            # in, fixed text out, nothing worth running.
            reason = "; ".join(dict.fromkeys(r for _, r in components))
            return Classification(EXPLORE, reason)
        return Classification(UNKNOWN, "nothing recognizable to classify")
    best = max(_PRIORITY[k] for k, _ in real)
    winners = [r for k, r in real if _PRIORITY[k] == best]
    kind = next(k for k, _ in real if _PRIORITY[k] == best)
    reason = "; ".join(dict.fromkeys(winners))
    if len(reason) > 240:
        reason = reason[:237] + "..."
    return Classification(kind, reason)


# --------------------------------------------------------------------------
# Path resolution
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class _Resolved:
    key: str          # canonical key: repo-relative, absolute, or ../ form
    display: str      # how to name it in a reason
    inside: bool      # inside the repo (or exactly a listed absolute path)
    is_edit: bool
    is_test: bool
    glob: bool
    unresolvable: bool = False  # relative path while cwd is unknown


class _Resolver:
    def __init__(self, edit_files, test_files, repo_root):
        self.repo_root = repo_root or "."
        self.root_abs = None
        if posixpath.isabs(self.repo_root):
            self.root_abs = posixpath.normpath(self.repo_root)
        self.edit_keys = frozenset(self._listed_key(p) for p in edit_files)
        self.test_keys = frozenset(self._listed_key(p) for p in test_files)

    def _listed_key(self, path):
        """Canonical key for a path from the edit/test lists."""
        path = str(path).strip()
        if posixpath.isabs(path):
            if self.root_abs and self._under_root(path) is not None:
                return self._under_root(path)
            return posixpath.normpath(path)
        return self._norm_rel(path)

    def _under_root(self, abspath):
        """Repo-relative form of abspath, or None if not under repo_root."""
        norm = posixpath.normpath(abspath)
        if norm == self.root_abs:
            return "."
        prefix = self.root_abs.rstrip("/") + "/"
        if norm.startswith(prefix):
            return norm[len(prefix):]
        return None

    @staticmethod
    def _norm_rel(path):
        norm = posixpath.normpath(path)
        return norm

    def resolve(self, path, cwd, glob=False):
        """Resolve a path token against cwd (a key like '.', 'src', '../x',
        an absolute path, or None when cwd is unknown)."""
        raw = path
        if path.startswith("~"):
            key = posixpath.normpath(path)
            return self._make(key, raw, False, glob)
        if posixpath.isabs(path):
            if self.root_abs:
                rel = self._under_root(path)
                if rel is not None:
                    return self._make(rel, rel, True, glob)
            key = posixpath.normpath(path)
            inside = key in self.edit_keys or key in self.test_keys
            return self._make(key, key, inside, glob)
        if cwd is None:
            return _Resolved(path, raw, False, False, False, glob, True)
        if posixpath.isabs(cwd) or cwd.startswith("~"):
            key = posixpath.normpath(posixpath.join(cwd, path))
            inside = key in self.edit_keys or key in self.test_keys
            return self._make(key, key, inside, glob)
        joined = path if cwd == "." else posixpath.join(cwd, path)
        key = posixpath.normpath(joined)
        inside = not (key == ".." or key.startswith("../"))
        return self._make(key, key, inside, glob)

    def _make(self, key, display, inside, glob):
        return _Resolved(
            key=key,
            display=display,
            inside=inside,
            is_edit=key in self.edit_keys,
            is_test=key in self.test_keys,
            glob=glob,
        )

    def glob_matches_listed(self, resolved):
        """True if a glob pattern could match an edit or test file."""
        for key in self.edit_keys | self.test_keys:
            if fnmatch.fnmatchcase(key, resolved.key):
                return True
        return False

    # Component builders -------------------------------------------------

    def read_component(self, path, cwd, glob=False):
        if path in ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr"):
            return (_NEUTRAL, "reading %s" % path)
        r = self.resolve(path, cwd, glob)
        if r.unresolvable:
            return (UNKNOWN, "cannot resolve path '%s' after unknown cd" % path)
        if r.glob:
            if self.glob_matches_listed(r):
                return (READ_EDIT, "reading files matching '%s'" % r.display)
            return (EXPLORE, "reading files matching '%s'" % r.display)
        if r.is_test:
            return (READ_EDIT, "reading test file '%s'" % r.display)
        if r.is_edit:
            return (READ_EDIT, "reading edit file '%s'" % r.display)
        if not r.inside:
            return (EXPLORE, "reading '%s' outside the repo" % r.display)
        return (EXPLORE, "reading non-edit file '%s'" % r.display)

    def write_component(self, path, cwd, glob=False, verb="writing to"):
        if path in ("/dev/null", "/dev/stdout", "/dev/stderr"):
            return (_NEUTRAL, "writing to %s" % path)
        r = self.resolve(path, cwd, glob)
        if r.unresolvable:
            return (UNKNOWN, "cannot resolve write target '%s' after unknown cd" % path)
        if r.glob:
            return (EDIT_FORBIDDEN,
                    "%s files matching '%s' cannot be verified as edit files"
                    % (verb, r.display))
        if r.is_test:
            return (EDIT_FORBIDDEN, "%s test file '%s'" % (verb, r.display))
        if r.is_edit:
            return (EDIT, "%s edit file '%s'" % (verb, r.display))
        if not r.inside:
            return (EDIT_FORBIDDEN, "%s '%s' outside the repo" % (verb, r.display))
        return (EDIT_FORBIDDEN, "%s non-edit file '%s'" % (verb, r.display))


# --------------------------------------------------------------------------
# Shell scanning: heredocs, separators, tokens. Conservative by design:
# anything this scanner cannot model becomes an UNKNOWN component.
# --------------------------------------------------------------------------

@dataclass
class _Token:
    kind: str            # 'word', 'redir', 'heredoc', 'herestring'
    value: str = ""      # word text, or heredoc delimiter
    op: str = ""         # redirect operator
    fd: object = None    # int fd, '&' for &> style, or None
    glob: bool = False   # word contains unquoted glob characters


@dataclass
class _Segment:
    text: str
    sep_before: object = None   # None, '&&', '||', ';', '|', '|&', '&', '\n'
    tokens: list = field(default_factory=list)
    heredocs: list = field(default_factory=list)  # (delimiter, quoted, body)
    problems: list = field(default_factory=list)  # UNKNOWN reasons


_HEREDOC_RE = re.compile(r"<<(-)?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def _find_heredocs_in_line(line):
    """Heredoc operators on one command line, outside quotes.

    Returns list of (delimiter, quoted, strip_tabs). Here-strings (<<<)
    and shifts inside $(( )) are not heredocs; they are flagged later.
    """
    found = []
    i, n = 0, len(line)
    quote = None
    while i < n:
        c = line[i]
        if quote == "'":
            if c == "'":
                quote = None
            i += 1
            continue
        if quote == '"':
            if c == "\\" and i + 1 < n:
                i += 2
                continue
            if c == '"':
                quote = None
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if c in "'\"":
            quote = c
            i += 1
            continue
        if c == "<" and line.startswith("<<", i) and not line.startswith("<<<", i):
            m = _HEREDOC_RE.match(line, i)
            if m:
                found.append((m.group(3), bool(m.group(2)), bool(m.group(1))))
                i = m.end()
                continue
        i += 1
    return found


def _extract_heredocs(command):
    """Split command into command text plus heredoc bodies, in order.

    Returns (command_text, heredocs, unterminated) where heredocs is a list
    of [delimiter, quoted, body] in the order their operators appear.
    """
    lines = command.split("\n")
    command_lines = []
    heredocs = []
    pending = []  # indexes into heredocs awaiting a body
    for line in lines:
        if pending:
            idx = pending[0]
            delim, _quoted, strip_tabs = heredocs[idx][0], heredocs[idx][1], heredocs[idx][3]
            candidate = line.lstrip("\t") if strip_tabs else line
            if candidate.strip() == delim:
                pending.pop(0)
            else:
                heredocs[idx][2].append(line)
            continue
        # Join backslash-newline continuations on command lines.
        if command_lines and command_lines[-1].endswith("\\") and \
                not command_lines[-1].endswith("\\\\"):
            command_lines[-1] = command_lines[-1][:-1] + line
            line = command_lines[-1]
            # Heredocs are detected on the joined line below only once;
            # a continuation line introducing a heredoc is vanishingly
            # rare and will be caught as an unterminated/unknown token.
            continue
        command_lines.append(line)
        for delim, quoted, strip_tabs in _find_heredocs_in_line(line):
            heredocs.append([delim, quoted, [], strip_tabs])
            pending.append(len(heredocs) - 1)
    out = [(d, q, "\n".join(body)) for d, q, body, _ in heredocs]
    return "\n".join(command_lines), out, bool(pending)


def _split_segments(text):
    """Split command text on separators outside quotes.

    Also records per-segment problems: expansions, command substitution,
    subshells, brace expansion, process substitution, here-strings.
    """
    segments = []
    buf = []
    problems = []
    sep_before = None
    i, n = 0, len(text)
    quote = None

    def flush(next_sep):
        nonlocal buf, problems, sep_before
        seg_text = "".join(buf).strip()
        if seg_text or problems:
            segments.append(_Segment(seg_text, sep_before, problems=problems))
        buf = []
        problems = []
        sep_before = next_sep

    def note(msg):
        if msg not in problems:
            problems.append(msg)

    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if quote == "'":
            buf.append(c)
            if c == "'":
                quote = None
            i += 1
            continue
        if quote == '"':
            if c == "\\" and nxt in '$`"\\\n':
                buf.append(c)
                buf.append(nxt)
                i += 2
                continue
            if c == "$" and (nxt.isalpha() or nxt in "_{(@*#?$!-0123456789"):
                note("variable or command expansion is not classified")
            if c == "`":
                note("command substitution is not classified")
            buf.append(c)
            if c == '"':
                quote = None
            i += 1
            continue
        # Unquoted.
        if c == "\\":
            buf.append(c)
            if nxt:
                buf.append(nxt)
                i += 2
            else:
                i += 1
            continue
        if c in "'\"":
            quote = c
            buf.append(c)
            i += 1
            continue
        if c == "#" and (i == 0 or text[i - 1] in " \t\n;&|"):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "$":
            if nxt == "(":
                note("command or arithmetic substitution is not classified")
            elif nxt.isalpha() or nxt in "_{@*#?$!-0123456789'\"":
                note("variable expansion is not classified")
            buf.append(c)
            i += 1
            continue
        if c == "`":
            note("command substitution is not classified")
            buf.append(c)
            i += 1
            continue
        if c in "()":
            note("subshell or grouping syntax is not classified")
            buf.append(c)
            i += 1
            continue
        if c == "{":
            close = text.find("}", i)
            inner = text[i + 1:close] if close != -1 else ""
            if "," in inner or (i == 0 or text[i - 1] in " \t\n;&|"):
                note("brace expansion or grouping is not classified")
            buf.append(c)
            i += 1
            continue
        if c == "<" and nxt == "(":
            note("process substitution is not classified")
            buf.append(c)
            i += 1
            continue
        if c == ">" and nxt == "(":
            note("process substitution is not classified")
            buf.append(c)
            i += 1
            continue
        if text.startswith("<<<", i):
            note("here-string is not classified")
            buf.append("<<<")
            i += 3
            continue
        # Separators.
        if text.startswith("&&", i):
            flush("&&")
            i += 2
            continue
        if text.startswith("||", i):
            flush("||")
            i += 2
            continue
        if text.startswith("|&", i):
            flush("|&")
            i += 2
            continue
        if c == "|":
            flush("|")
            i += 1
            continue
        if c == ";":
            if nxt == ";":
                note("case syntax is not classified")
                buf.append(";;")
                i += 2
                continue
            flush(";")
            i += 1
            continue
        if c == "\n":
            flush("\n")
            i += 1
            continue
        if c == "&":
            prev = "".join(buf).rstrip()
            if nxt == ">" or prev.endswith(">") or prev.endswith("<"):
                buf.append(c)  # part of a redirect: &>, >&, <&
                i += 1
                continue
            flush("&")
            i += 1
            continue
        buf.append(c)
        i += 1
    flush(None)
    return segments


_REDIR_OPS = ("&>>", "&>", ">>", ">|", "<>", ">&", "<&", ">", "<")


def _tokenize(text):
    """Tokenize one segment. Returns (tokens, error_or_None)."""
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t":
            i += 1
            continue
        # fd-prefixed redirect, e.g. 2>file, 1>>, 0<file
        m = re.match(r"(\d+)(>>|>\||<>|>&|<&|>|<)", text[i:])
        if m:
            tokens.append(_Token("redir", op=m.group(2), fd=int(m.group(1))))
            i += m.end()
            continue
        if text.startswith("<<<", i):
            tokens.append(_Token("herestring", op="<<<"))
            i += 3
            continue
        if text.startswith("<<", i):
            m = _HEREDOC_RE.match(text, i)
            if not m:
                return tokens, "malformed heredoc operator"
            tokens.append(_Token("heredoc", value=m.group(3)))
            i = m.end()
            continue
        matched_op = None
        for op in _REDIR_OPS:
            if text.startswith(op, i):
                matched_op = op
                break
        if matched_op:
            fd = "&" if matched_op.startswith("&") else None
            tokens.append(_Token("redir", op=matched_op, fd=fd))
            i += len(matched_op)
            continue
        # A word: quoted and unquoted runs concatenate.
        value = []
        glob = False
        while i < n:
            c = text[i]
            if c in " \t":
                break
            if c in "><":
                break
            if c == "&" and i + 1 < n and text[i + 1] == ">":
                break
            if c == "'":
                end = text.find("'", i + 1)
                if end == -1:
                    return tokens, "unbalanced single quote"
                value.append(text[i + 1:end])
                i = end + 1
                continue
            if c == '"':
                i += 1
                closed = False
                while i < n:
                    if text[i] == "\\" and i + 1 < n and text[i + 1] in '$`"\\':
                        value.append(text[i + 1])
                        i += 2
                        continue
                    if text[i] == '"':
                        closed = True
                        i += 1
                        break
                    value.append(text[i])
                    i += 1
                if not closed:
                    return tokens, "unbalanced double quote"
                continue
            if c == "\\":
                if i + 1 < n:
                    value.append(text[i + 1])
                    i += 2
                else:
                    i += 1
                continue
            if c in "*?":
                glob = True
            if c == "[" and "]" in text[i + 1:]:
                glob = True
            value.append(c)
            i += 1
        tokens.append(_Token("word", value="".join(value), glob=glob))
    return tokens, None


# --------------------------------------------------------------------------
# Flag parsing helper. Unknown flags are an error: fail closed.
# --------------------------------------------------------------------------

def _parse_flags(args, short="", short_value="", long=(), long_value=(),
                 allow_dash_numbers=False):
    """Parse args against a whitelist.

    Returns (flags, positionals, error). flags maps flag name to True or to
    its value (last one wins). Positionals are _Token objects so glob
    information survives.
    """
    flags = {}
    positionals = []
    i = 0
    end_of_flags = False
    while i < len(args):
        tok = args[i]
        word = tok.value
        if end_of_flags or word == "-" or not word.startswith("-") or word == "":
            positionals.append(tok)
            i += 1
            continue
        if word == "--":
            end_of_flags = True
            i += 1
            continue
        if allow_dash_numbers and re.fullmatch(r"-\d+", word):
            flags["n"] = word[1:]
            i += 1
            continue
        if word.startswith("--"):
            name, eq, val = word[2:].partition("=")
            if name in long:
                if eq:
                    return flags, positionals, "flag --%s takes no value" % name
                flags[name] = True
            elif name in long_value:
                if eq:
                    flags[name] = val
                elif i + 1 < len(args):
                    i += 1
                    flags[name] = args[i].value
                else:
                    return flags, positionals, "flag --%s needs a value" % name
            else:
                return flags, positionals, "unrecognized flag --%s" % name
            i += 1
            continue
        # Short flag cluster.
        cluster = word[1:]
        j = 0
        consumed_next = False
        while j < len(cluster):
            ch = cluster[j]
            if ch in short:
                flags[ch] = True
                j += 1
                continue
            if ch in short_value:
                rest = cluster[j + 1:]
                if rest.startswith("="):
                    rest = rest[1:]
                if rest:
                    flags[ch] = rest
                elif i + 1 < len(args):
                    flags[ch] = args[i + 1].value
                    consumed_next = True
                else:
                    return flags, positionals, "flag -%s needs a value" % ch
                j = len(cluster)
                continue
            return flags, positionals, "unrecognized flag -%s" % ch
        i += 2 if consumed_next else 1
    return flags, positionals, None


def _unknown(reason):
    return (UNKNOWN, reason)


def _explore(reason):
    return (EXPLORE, reason)


# --------------------------------------------------------------------------
# Recognized write patterns inside python / node code (heredoc or -c/-e).
# Anything not recognized, or any banned call, keeps the segment UNKNOWN
# (or EDIT_FORBIDDEN when a literal non-edit write target is seen).
# --------------------------------------------------------------------------

_PY_BANNED = [
    "subprocess", "shutil", "socket", "urllib", "requests", "importlib",
    "ctypes", "pty", "os.system", "os.popen", "os.remove", "os.unlink",
    "os.rename", "os.replace", "os.mkdir", "os.rmdir", "os.chmod",
    "os.truncate", "os.symlink", "os.link", "os.exec", "os.spawn",
    "eval(", "exec(", "compile(", "__import__", "getattr(", "setattr(",
    "globals(", "locals(",
]
_PY_OPEN_RE = re.compile(
    r"\bopen\s*\(\s*(['\"])((?:(?!\1).)*)\1"
    r"(?:\s*,\s*(['\"])((?:(?!\3).)*)\3)?")
_PY_ANY_OPEN_RE = re.compile(r"\bopen\s*\(")
_PY_PATH_ASSIGN_RE = re.compile(
    r"^\s*([A-Za-z_]\w*)\s*=\s*(?:pathlib\.)?Path\s*\(\s*(['\"])((?:(?!\2).)*)\2\s*\)",
    re.M)
_PY_PATH_WRITE_RE = re.compile(
    r"(?:pathlib\.)?Path\s*\(\s*(['\"])((?:(?!\1).)*)\1\s*\)\s*\.\s*write_(?:text|bytes)\s*\(")
_PY_RECEIVER_WRITE_RE = re.compile(r"([A-Za-z_]\w*)\s*\.\s*write_(?:text|bytes)\s*\(")
_WRITE_MODES = ("w", "a", "x", "r+", "w+", "a+", "x+")


def _scan_python_code(code, resolver, cwd):
    components = []
    for banned in _PY_BANNED:
        if banned in code:
            components.append(_unknown(
                "python code uses %s, not a recognized edit pattern" % banned))
            break
    writes = []
    literal_opens = 0
    for m in _PY_OPEN_RE.finditer(code):
        literal_opens += 1
        path, mode = m.group(2), m.group(4) or "r"
        if any(mode.startswith(w) or w in mode for w in _WRITE_MODES) or \
                "+" in mode:
            writes.append(path)
    if len(_PY_ANY_OPEN_RE.findall(code)) > literal_opens:
        components.append(_unknown(
            "python code opens a non-literal path, cannot verify target"))
    path_vars = {m.group(1): m.group(3)
                 for m in _PY_PATH_ASSIGN_RE.finditer(code)}
    for m in _PY_PATH_WRITE_RE.finditer(code):
        writes.append(m.group(2))
    for m in _PY_RECEIVER_WRITE_RE.finditer(code):
        name = m.group(1)
        if name in path_vars:
            writes.append(path_vars[name])
        elif not code[max(0, m.start() - 1):m.start()].endswith(")"):
            components.append(_unknown(
                "python code writes through unknown receiver '%s'" % name))
    if not writes and not components:
        components.append(_unknown(
            "python code with no recognized edit-file write"))
    for path in writes:
        components.append(resolver.write_component(path, cwd))
    return components


_NODE_BANNED = [
    "child_process", "execSync", "execFile", "spawn", "unlink", "rmSync",
    "rmdir", "rename", "mkdir", "chmod", "truncate", "copyFile", "cpSync",
    "symlink", "linkSync", "process.binding", "eval(",
]
_NODE_WRITE_RE = re.compile(
    r"\b(?:writeFileSync|appendFileSync|createWriteStream|writeFile)\s*"
    r"\(\s*(['\"])((?:(?!\1).)*)\1")
_NODE_ANY_WRITE_RE = re.compile(
    r"\b(?:writeFileSync|appendFileSync|createWriteStream|writeFile)\s*\(")


def _scan_node_code(code, resolver, cwd):
    components = []
    for banned in _NODE_BANNED:
        if banned in code:
            components.append(_unknown(
                "node code uses %s, not a recognized edit pattern" % banned))
            break
    writes = [m.group(2) for m in _NODE_WRITE_RE.finditer(code)]
    if len(_NODE_ANY_WRITE_RE.findall(code)) > len(writes):
        components.append(_unknown(
            "node code writes to a non-literal path, cannot verify target"))
    if not writes and not components:
        components.append(_unknown(
            "node code with no recognized edit-file write"))
    for path in writes:
        components.append(resolver.write_component(path, cwd))
    return components


# --------------------------------------------------------------------------
# Per-command handlers. Each returns a list of components.
# ctx keys: resolver, cwd, stdin_pipe (bool), heredoc_bodies (list of str),
# has_write_redirect (bool), input_components (from < redirects).
# --------------------------------------------------------------------------

def _read_paths(ctx, tokens):
    return [ctx["resolver"].read_component(t.value, ctx["cwd"], t.glob)
            for t in tokens]


def _stdin_component(ctx, what):
    """Component for a command reading stdin with no file arguments."""
    if ctx["heredoc_bodies"]:
        return [(_NEUTRAL, "%s reading heredoc input" % what)]
    if ctx["input_components"]:
        return []  # the < redirect already contributed its component
    if ctx["stdin_pipe"]:
        return [(_NEUTRAL, "%s reading piped input" % what)]
    return [_unknown("%s with no file would read from the terminal" % what)]


def _flag_error(cmd, error):
    return [_unknown("%s: %s" % (cmd, error))]


def _h_ls(ctx, args):
    flags, pos, err = _parse_flags(
        args, short="aAbBcCdDfFgGhHikKlLmMnNoOpqQrRsStTuUvVxX1",
        long=("all", "almost-all", "recursive", "human-readable", "color",
              "group-directories-first", "help", "version"),
        long_value=("color", "sort", "format", "time-style", "ignore"))
    if err:
        return _flag_error("ls", err)
    if pos:
        names = ", ".join("'%s'" % t.value for t in pos[:3])
        return [_explore("listing %s; the pack already holds the tree" % names)]
    return [_explore("listing the directory; the pack already holds the tree")]


def _h_pwd(ctx, args):
    _flags, pos, err = _parse_flags(args, short="LP",
                                    long=("logical", "physical", "help"))
    if err or pos:
        return [_unknown("unrecognized pwd invocation")]
    return [_explore("printing the working directory")]


def _h_tree(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="adfpugsDFin",
        short_value="LIP",
        long=("dirsfirst", "help", "version", "noreport"),
        long_value=("filelimit",))
    if err:
        return _flag_error("tree", err)
    return [_explore("printing a directory tree; the pack already holds it")]


def _h_find(ctx, args):
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    components = []
    paths = []
    i = 0
    # Leading path arguments come before the first predicate.
    while i < len(args) and not args[i].value.startswith("-") and \
            args[i].value not in ("!", "(", ")"):
        paths.append(args[i])
        i += 1
    safe_value = {"-name", "-iname", "-path", "-ipath", "-regex", "-iregex",
                  "-type", "-maxdepth", "-mindepth", "-size", "-mtime",
                  "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-perm",
                  "-user", "-group", "-newer", "-links", "-inum"}
    safe_flag = {"-print", "-print0", "-ls", "-empty", "-o", "-a", "-not",
                 "-and", "-or", "!", "(", ")", "-depth", "-prune",
                 "-readable", "-writable", "-executable", "-true", "-false",
                 "-quit", "-ignore_readdir_race", "-mount", "-xdev"}
    while i < len(args):
        word = args[i].value
        if word in safe_value:
            i += 2
            continue
        if word in safe_flag:
            i += 1
            continue
        if word in ("-exec", "-execdir", "-ok", "-okdir"):
            components.append(_unknown(
                "find %s runs an arbitrary command" % word))
            break  # the rest is the exec'd command, not predicates
        if word == "-delete":
            where = paths[0].value if paths else "."
            components.append((EDIT_FORBIDDEN,
                               "find -delete would delete files under '%s'"
                               % where))
            i += 1
            continue
        if word in ("-fprintf", "-fprint", "-fprint0", "-fls"):
            if i + 1 < len(args):
                components.append(resolver.write_component(
                    args[i + 1].value, cwd, args[i + 1].glob))
            else:
                components.append(_unknown("find %s with no output file" % word))
            i += 2
            continue
        components.append(_unknown("unrecognized find predicate '%s'" % word))
        i += 1
    where = ", ".join("'%s'" % t.value for t in paths[:3]) or "'.'"
    components.append(_explore(
        "searching %s; the pack already holds the tree" % where))
    return components


def _generic_reader(cmd, short, short_value="", long=(), long_value=(),
                    allow_dash_numbers=False):
    def handler(ctx, args):
        _flags, pos, err = _parse_flags(
            args, short=short, short_value=short_value, long=long,
            long_value=long_value, allow_dash_numbers=allow_dash_numbers)
        if err:
            return _flag_error(cmd, err)
        files = [t for t in pos if t.value != "-"]
        if files:
            return _read_paths(ctx, files)
        return _stdin_component(ctx, cmd)
    return handler


def _h_grep(ctx, args, cmd="grep"):
    flags, pos, err = _parse_flags(
        args, short="rRnHhivlLcEFwxsqoIa",
        short_value="mABCefgdD",
        long=("recursive", "line-number", "ignore-case", "invert-match",
              "files-with-matches", "files-without-match", "count",
              "extended-regexp", "fixed-strings", "word-regexp",
              "line-regexp", "only-matching", "with-filename",
              "no-filename", "quiet", "silent", "text", "binary-files",
              "help", "version"),
        long_value=("max-count", "after-context", "before-context",
                    "context", "regexp", "file", "include", "exclude",
                    "exclude-dir", "devices", "directories", "label",
                    "binary-files"))
    if err:
        return _flag_error(cmd, err)
    components = []
    if "f" in flags or "file" in flags:
        pattern_file = flags.get("f") or flags.get("file")
        components.append(ctx["resolver"].read_component(
            pattern_file, ctx["cwd"]))
    has_pattern = "e" in flags or "regexp" in flags or bool(pos)
    if not has_pattern:
        return [_unknown("%s with no pattern" % cmd)]
    paths = pos[1:] if ("e" not in flags and "regexp" not in flags) else pos
    paths = [t for t in paths if t.value != "-"]
    if paths:
        components.extend(_read_paths(ctx, paths))
    elif flags.get("r") or flags.get("R") or flags.get("recursive"):
        components.append(_explore(
            "%s searching the whole tree; the pack already holds it" % cmd))
    else:
        components.extend(_stdin_component(ctx, cmd))
    return components


def _h_rg(ctx, args):
    flags, pos, err = _parse_flags(
        args, short="nHivlLcFwsq",
        short_value="mABCegt",
        long=("line-number", "ignore-case", "invert-match",
              "files-with-matches", "count", "fixed-strings",
              "word-regexp", "quiet", "files", "hidden", "no-ignore",
              "help", "version"),
        long_value=("max-count", "after-context", "before-context",
                    "context", "regexp", "glob", "type", "max-depth"))
    if err:
        return _flag_error("rg", err)
    if flags.get("files"):
        return [_explore("listing files; the pack already holds the tree")]
    if not pos and "e" not in flags and "regexp" not in flags:
        return [_unknown("rg with no pattern")]
    paths = pos[1:] if ("e" not in flags and "regexp" not in flags) else pos
    if paths:
        return _read_paths(ctx, paths)
    return [_explore("rg searching the whole tree; the pack already holds it")]


_SED_WRITE_CMD_RE = re.compile(
    r"(?:^|[;{}])\s*(?:[0-9]+|\$|/[^/]*/)?\s*"
    r"(?:,\s*(?:[0-9]+|\$|/[^/]*/))?\s*w\s+(\S+)")
_SED_SUB_WRITE_RE = re.compile(
    r"s(.)(?:(?!\1).)*\1(?:(?!\1).)*\1[a-zA-Z0-9]*w\s+(\S+)")
_SED_SUB_EXEC_RE = re.compile(
    r"s(.)(?:(?!\1).)*\1(?:(?!\1).)*\1[a-zA-Z0-9]*e(?:\s|$|;)")
_SED_EXEC_CMD_RE = re.compile(r"(?:^|[;{}])\s*(?:[0-9]+|\$)?\s*e(?:\s|$|;)")
_SED_READ_CMD_RE = re.compile(
    r"(?:^|[;{}])\s*(?:[0-9]+|\$|/[^/]*/)?\s*[rR]\s+(\S+)")


def _sed_script_components(ctx, script):
    components = []
    for m in _SED_WRITE_CMD_RE.finditer(script):
        components.append(ctx["resolver"].write_component(
            m.group(1), ctx["cwd"]))
    for m in _SED_SUB_WRITE_RE.finditer(script):
        components.append(ctx["resolver"].write_component(
            m.group(2), ctx["cwd"]))
    if _SED_SUB_EXEC_RE.search(script) or _SED_EXEC_CMD_RE.search(script):
        components.append(_unknown("sed script executes a command"))
    for m in _SED_READ_CMD_RE.finditer(script):
        components.append(ctx["resolver"].read_component(
            m.group(1), ctx["cwd"]))
    return components


def _h_sed(ctx, args):
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    in_place = False
    backup_suffix = ""
    scripts = []
    files = []
    i = 0
    end_of_flags = False
    while i < len(args):
        word = args[i].value
        if end_of_flags or not word.startswith("-") or word == "-":
            files.append(args[i])
            i += 1
            continue
        if word == "--":
            end_of_flags = True
            i += 1
            continue
        if word.startswith("--"):
            name, eq, val = word[2:].partition("=")
            if name in ("quiet", "silent", "regexp-extended", "separate",
                        "null-data", "help", "version"):
                i += 1
                continue
            if name == "in-place":
                in_place = True
                backup_suffix = val if eq else ""
                i += 1
                continue
            if name in ("expression", "file"):
                if name == "file":
                    return [_unknown(
                        "sed script from a file cannot be inspected")]
                if eq:
                    scripts.append(val)
                    i += 1
                elif i + 1 < len(args):
                    scripts.append(args[i + 1].value)
                    i += 2
                else:
                    return [_unknown("sed --expression needs a value")]
                continue
            return [_unknown("sed: unrecognized flag --%s" % name)]
        cluster = word[1:]
        j = 0
        consumed_next = False
        while j < len(cluster):
            ch = cluster[j]
            if ch in "nErsz":
                j += 1
                continue
            if ch == "i":
                in_place = True
                rest = cluster[j + 1:]
                if rest:
                    backup_suffix = rest
                elif i + 1 < len(args) and args[i + 1].value == "":
                    consumed_next = True  # BSD style: sed -i '' 'script'
                j = len(cluster)
                continue
            if ch == "e":
                rest = cluster[j + 1:]
                if rest:
                    scripts.append(rest)
                elif i + 1 < len(args):
                    scripts.append(args[i + 1].value)
                    consumed_next = True
                else:
                    return [_unknown("sed -e needs a script")]
                j = len(cluster)
                continue
            if ch == "f":
                return [_unknown("sed script from a file cannot be inspected")]
            return [_unknown("sed: unrecognized flag -%s" % ch)]
        i += 2 if consumed_next else 1
    if not scripts:
        if not files:
            return [_unknown("sed with no script")]
        scripts.append(files.pop(0).value)
    components = []
    for script in scripts:
        components.extend(_sed_script_components(ctx, script))
    real_files = [t for t in files if t.value != "-"]
    if in_place:
        if not real_files:
            components.append(_unknown("sed -i with no file to edit"))
        for tok in real_files:
            components.append(resolver.write_component(
                tok.value, cwd, tok.glob, verb="editing in place"))
            if backup_suffix:
                components.append(resolver.write_component(
                    tok.value + backup_suffix, cwd, tok.glob,
                    verb="writing backup file"))
        return components
    if real_files:
        components.extend(_read_paths(ctx, real_files))
    else:
        components.extend(_stdin_component(ctx, "sed"))
    return components


def _h_echo(ctx, args):
    _flags, pos, err = _parse_flags(args, short="neE")
    if err:
        # echo prints unknown flags literally in bash; still fail closed
        # unless the submit token is present in a plain echo.
        pos = args
    text = " ".join(t.value for t in pos)
    if SUBMIT_TOKEN in text:
        return [(SUBMIT, "echo of the submit token")]
    if ctx["has_write_redirect"] or ctx["stdout_pipe"]:
        return [(_NEUTRAL, "echo into a redirect or pipe")]
    return [_explore("echo of fixed text, nothing to run")]


def _h_printf(ctx, args):
    text = " ".join(t.value for t in args)
    if SUBMIT_TOKEN in text:
        return [_unknown("submit token is only recognized in an echo")]
    if ctx["has_write_redirect"] or ctx["stdout_pipe"]:
        return [(_NEUTRAL, "printf into a redirect or pipe")]
    return [_explore("printf of fixed text, nothing to run")]


def _h_tee(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="ai", long=("append", "ignore-interrupts", "help",
                                "version"))
    if err:
        return _flag_error("tee", err)
    if not pos:
        return _stdin_component(ctx, "tee")
    components = [ctx["resolver"].write_component(
        t.value, ctx["cwd"], t.glob, verb="tee writing to") for t in pos]
    if not ctx["stdin_pipe"] and not ctx["heredoc_bodies"] and \
            not ctx["input_components"]:
        components.append(_unknown(
            "tee with no piped or redirected input would read from "
            "the terminal"))
    return components


def _h_cp(ctx, args, cmd="cp"):
    _flags, pos, err = _parse_flags(
        args, short="rRfivnapP", short_value="m",
        long=("recursive", "force", "interactive",
                                       "verbose", "no-clobber", "archive",
                                       "preserve", "help", "version"),
        long_value=("target-directory",))
    if err:
        return _flag_error(cmd, err)
    if len(pos) < 2:
        return [_unknown("%s needs a source and a destination" % cmd)]
    dst = pos[-1]
    return [ctx["resolver"].write_component(
        dst.value, ctx["cwd"], dst.glob, verb="%s writing to" % cmd)]


def _h_mv(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="fivn", long=("force", "interactive", "verbose",
                                  "no-clobber", "help", "version"))
    if err:
        return _flag_error("mv", err)
    if len(pos) < 2:
        return [_unknown("mv needs a source and a destination")]
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    components = []
    dst = pos[-1]
    components.append(resolver.write_component(
        dst.value, cwd, dst.glob, verb="mv writing to"))
    for src in pos[:-1]:
        r = resolver.resolve(src.value, cwd, src.glob)
        if not (r.is_edit and not r.is_test):
            components.append((EDIT_FORBIDDEN,
                               "mv would remove non-edit file '%s'"
                               % r.display))
    return components


def _h_rm(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="rRfivd", long=("recursive", "force", "interactive",
                                    "verbose", "dir", "help", "version"))
    if err:
        return _flag_error("rm", err)
    if not pos:
        return [_unknown("rm with no target")]
    first = pos[0]
    r = ctx["resolver"].resolve(first.value, ctx["cwd"], first.glob)
    return [(EDIT_FORBIDDEN, "rm would delete '%s'" % r.display)]


def _h_touch(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="acmh", short_value="tdr",
        long=("no-create", "help", "version"),
        long_value=("date", "reference", "time"))
    if err:
        return _flag_error("touch", err)
    if not pos:
        return [_unknown("touch with no target")]
    return [ctx["resolver"].write_component(t.value, ctx["cwd"], t.glob,
                                             verb="touch writing to")
            for t in pos]


def _h_mkdir(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="pv", short_value="m",
        long=("parents", "verbose", "help", "version"), long_value=("mode",))
    if err:
        return _flag_error("mkdir", err)
    if not pos:
        return [_unknown("mkdir with no target")]
    return [ctx["resolver"].write_component(t.value, ctx["cwd"], t.glob,
                                             verb="mkdir creating")
            for t in pos]


def _h_chmod(ctx, args, cmd="chmod"):
    _flags, pos, err = _parse_flags(
        args, short="Rvfch", long=("recursive", "verbose", "force",
                                   "changes", "help", "version"),
        long_value=("reference",))
    if err:
        return _flag_error(cmd, err)
    if len(pos) < 2:
        return [_unknown("%s needs a mode and a file" % cmd)]
    return [ctx["resolver"].write_component(t.value, ctx["cwd"], t.glob,
                                             verb="%s changing" % cmd)
            for t in pos[1:]]


def _h_ln(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="sfvni", short_value="t",
        long=("symbolic", "force", "verbose", "no-dereference",
              "interactive", "help", "version"),
        long_value=("target-directory",))
    if err:
        return _flag_error("ln", err)
    if not pos:
        return [_unknown("ln with no target")]
    link = pos[-1]
    r = ctx["resolver"].resolve(link.value, ctx["cwd"], link.glob)
    return [(EDIT_FORBIDDEN, "ln would create link '%s'" % r.display)]


def _h_dd(ctx, args):
    components = []
    has_input = any(t.value.startswith("if=") for t in args) or \
        ctx["stdin_pipe"] or ctx["heredoc_bodies"] or ctx["input_components"]
    for tok in args:
        if tok.value.startswith("of="):
            components.append(ctx["resolver"].write_component(
                tok.value[3:], ctx["cwd"], verb="dd writing to"))
    if not components:
        return [_unknown("dd with no of= target is not classified")]
    if not has_input:
        components.append(_unknown(
            "dd with no if= input would read from the terminal"))
    return components


def _h_truncate(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="c", short_value="sr", long=("no-create", "help",
                                                 "version"),
        long_value=("size", "reference"))
    if err:
        return _flag_error("truncate", err)
    if not pos:
        return [_unknown("truncate with no target")]
    return [ctx["resolver"].write_component(t.value, ctx["cwd"], t.glob,
                                             verb="truncate writing to")
            for t in pos]


def _h_sort(ctx, args):
    flags, pos, err = _parse_flags(
        args, short="rnufbhM", short_value="kto",
        long=("reverse", "numeric-sort", "unique", "ignore-case", "help",
              "version"),
        long_value=("key", "field-separator", "output"))
    if err:
        return _flag_error("sort", err)
    components = []
    output = flags.get("o") or flags.get("output")
    if output:
        components.append(ctx["resolver"].write_component(
            output, ctx["cwd"], verb="sort writing to"))
    files = [t for t in pos if t.value != "-"]
    if files:
        components.extend(_read_paths(ctx, files))
    elif not output:
        components.extend(_stdin_component(ctx, "sort"))
    return components


def _h_diff(ctx, args):
    _flags, pos, err = _parse_flags(
        args, short="urqNiwBy", short_value="C U".replace(" ", ""),
        long=("unified", "recursive", "brief", "new-file", "ignore-case",
              "ignore-all-space", "ignore-blank-lines", "side-by-side",
              "help", "version"),
        long_value=("label", "context", "unified"))
    if err:
        return _flag_error("diff", err)
    files = [t for t in pos if t.value != "-"]
    if len(files) < 2:
        return [_unknown("diff needs two files")]
    return _read_paths(ctx, files)


def _h_patch(ctx, args):
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    flags, pos, err = _parse_flags(
        args, short="RfstNEubc", short_value="pidro",
        long=("dry-run", "reverse", "force", "batch", "forward",
              "ignore-whitespace", "help", "version"),
        long_value=("strip", "input", "directory", "reject-file", "output"))
    if err:
        return _flag_error("patch", err)
    directory = flags.get("d") or flags.get("directory")
    if directory:
        r = resolver.resolve(directory, cwd)
        cwd = None if r.unresolvable else r.key
    components = []
    output = flags.get("o") or flags.get("output")
    reject = flags.get("r") or flags.get("reject-file")
    if reject:
        components.append(resolver.write_component(
            reject, cwd, verb="patch writing reject file"))
    if not flags.get("i") and not flags.get("input") and \
            not ctx["stdin_pipe"] and not ctx["heredoc_bodies"] and \
            not ctx["input_components"]:
        components.append(_unknown(
            "patch with no input file or redirect would read from "
            "the terminal"))
    if flags.get("dry-run"):
        components.append((READ_EDIT, "patch --dry-run inspects a change"))
        return components
    if output:
        components.append(resolver.write_component(
            output, cwd, verb="patch writing to"))
        return components
    targets = [t for t in pos if t.value != "-"]
    if targets:
        for tok in targets:
            components.append(resolver.write_component(
                tok.value, cwd, tok.glob, verb="patch writing to"))
        return components
    components.append((EDIT, "patch applied; patch contents are not "
                             "inspected by the gate"))
    return components


def _h_git(ctx, args):
    if not args:
        return [_unknown("bare git invocation")]
    sub = args[0].value
    rest = args[1:]
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    if sub == "apply":
        flags, pos, err = _parse_flags(
            rest, short="", short_value="p",
            long=("check", "stat", "numstat", "summary", "cached", "index",
                  "reverse", "verbose", "whitespace", "help"),
            long_value=("directory", "whitespace", "exclude", "include"))
        if err:
            return _flag_error("git apply", err)
        if flags.get("check") or flags.get("stat") or flags.get("numstat"):
            components = [(READ_EDIT, "git apply --check inspects a change")]
            if not pos and not ctx["stdin_pipe"] and \
                    not ctx["heredoc_bodies"] and \
                    not ctx["input_components"]:
                components.append(_unknown(
                    "git apply with no patch file or redirect would read "
                    "from the terminal"))
            return components
        components = [(EDIT, "git apply; patch contents are not inspected "
                             "by the gate")]
        if not pos and not ctx["stdin_pipe"] and \
                not ctx["heredoc_bodies"] and not ctx["input_components"]:
            components.append(_unknown(
                "git apply with no patch file or redirect would read "
                "from the terminal"))
        return components
    if sub in ("status", "log", "show", "branch", "rev-parse", "describe",
               "remote"):
        if sub == "branch" and any(not t.value.startswith("-") for t in rest):
            return [_unknown("git branch with a name creates a branch")]
        if sub == "remote" and rest and rest[0].value not in ("-v", "--verbose"):
            return [_unknown("git remote subcommand is not classified")]
        return [_explore("git %s is exploration; the pack holds the state"
                         % sub)]
    if sub == "diff":
        components = []
        paths = []
        for tok in rest:
            if tok.value.startswith("--output="):
                components.append(resolver.write_component(
                    tok.value[len("--output="):], cwd,
                    verb="git diff writing to"))
            elif tok.value == "--":
                continue
            elif tok.value.startswith("-"):
                if tok.value in ("--stat", "--name-only", "--name-status",
                                 "--cached", "--staged", "--check", "-w",
                                 "--ignore-all-space", "--word-diff"):
                    continue
                components.append(_unknown(
                    "unrecognized git diff flag '%s'" % tok.value))
            else:
                paths.append(tok)
        if paths:
            components.extend(_read_paths(ctx, paths))
        elif not components:
            components.append(_explore(
                "git diff across the repo is exploration"))
        return components
    return [_unknown("git %s is not classified" % sub)]


def _run_tests(reason):
    return [(RUN_TESTS, reason)]


def _h_npm(ctx, args, cmd="npm"):
    words = [t.value for t in args]
    if words and words[0] in ("--version", "-v", "version"):
        return [_explore("%s version check" % cmd)]
    if words and words[0] in ("test", "t"):
        return _run_tests("%s test" % cmd)
    if len(words) >= 2 and words[0] == "run" and words[1] == "test":
        return _run_tests("%s run test" % cmd)
    if len(words) >= 2 and words[0] == "run" and \
            words[1].startswith("test:"):
        return _run_tests("%s run %s" % (cmd, words[1]))
    return [_unknown("%s %s is not a recognized test run"
                     % (cmd, words[0] if words else ""))]


def _h_npx(ctx, args):
    words = [t.value for t in args]
    if words and words[0] in ("vitest", "jest"):
        return _run_tests("npx %s" % words[0])
    return [_unknown("npx %s would fetch or run an unrecognized package"
                     % (words[0] if words else ""))]


def _h_js_test_runner(ctx, args, cmd):
    words = [t.value for t in args]
    for word in words:
        if word.startswith("--outputFile") or word.startswith("--coverage"):
            return [_unknown("%s flag %s writes report files" % (cmd, word))]
    return _run_tests("%s test run" % cmd)


def _h_pytest(ctx, args):
    _flags, _pos, err = _parse_flags(
        args, short="vqxsh", short_value="km",
        long=("verbose", "quiet", "exitfirst", "capture", "collect-only",
              "last-failed", "failed-first", "new-first", "help",
              "version", "strict-markers", "disable-warnings"),
        long_value=("tb", "maxfail", "keyword", "markexpr", "capture",
                    "deselect", "ignore", "rootdir"))
    if err:
        return _flag_error("pytest", err)
    return _run_tests("pytest test run")


def _h_python(ctx, args, cmd="python3"):
    words = [t.value for t in args]
    if words and words[0] in ("--version", "-V", "--help", "-h"):
        return [_explore("%s version or help check" % cmd)]
    if len(words) >= 2 and words[0] == "-m":
        module = words[1]
        if module == "unittest":
            return _run_tests("%s -m unittest" % cmd)
        if module == "pytest":
            return _h_pytest(ctx, args[2:])
        return [_unknown("%s -m %s runs an unrecognized module"
                         % (cmd, module))]
    if words and words[0] == "-c":
        if len(words) < 2:
            return [_unknown("%s -c with no code" % cmd)]
        return _scan_python_code(words[1], ctx["resolver"], ctx["cwd"])
    if not words or words == ["-"]:
        if ctx["heredoc_bodies"]:
            components = []
            for body in ctx["heredoc_bodies"]:
                components.extend(_scan_python_code(
                    body, ctx["resolver"], ctx["cwd"]))
            return components
        return [_unknown("%s reading a script from stdin is not classified"
                         % cmd)]
    return [_unknown("%s running '%s' is not a recognized edit or test run"
                     % (cmd, words[0]))]


def _h_node(ctx, args):
    words = [t.value for t in args]
    if words and words[0] in ("--version", "-v", "--help", "-h"):
        return [_explore("node version or help check")]
    if words and words[0] == "--test":
        return _run_tests("node --test")
    if words and words[0] in ("-e", "--eval"):
        if len(words) < 2:
            return [_unknown("node -e with no code")]
        return _scan_node_code(words[1], ctx["resolver"], ctx["cwd"])
    if not words or words == ["-"]:
        if ctx["heredoc_bodies"]:
            components = []
            for body in ctx["heredoc_bodies"]:
                components.extend(_scan_node_code(
                    body, ctx["resolver"], ctx["cwd"]))
            return components
        return [_unknown("node reading a script from stdin is not classified")]
    return [_unknown("node running '%s' is not a recognized edit or test run"
                     % words[0])]


def _h_cd(ctx, args):
    """Returns (components, new_cwd). new_cwd None means unknown cwd."""
    resolver, cwd = ctx["resolver"], ctx["cwd"]
    pos = [t for t in args if t.value not in ("-L", "-P", "--")]
    flags = [t.value for t in args if t.value.startswith("-")
             and t.value not in ("-L", "-P", "--", "-")]
    if flags:
        return [_unknown("unrecognized cd flag '%s'" % flags[0])], cwd
    if len(pos) > 1:
        return [_unknown("cd with more than one argument")], cwd
    if not pos:
        return [_explore("cd to the home directory, outside the repo")], "~"
    target = pos[0]
    if target.value == "-":
        return [_unknown("cd - goes to an unknown previous directory")], None
    if target.glob:
        return [_unknown("cd to a glob pattern '%s'" % target.value)], None
    r = resolver.resolve(target.value, cwd)
    if r.unresolvable:
        return [_unknown("cd '%s' after an unknown cd" % target.value)], None
    if r.inside:
        return [_explore("cd into '%s'" % r.display)], r.key
    return [_explore("cd to '%s' outside the repo" % r.display)], r.key


_NETWORK_CMDS = {"curl", "wget", "ssh", "scp", "sftp", "nc", "netcat",
                 "telnet", "ftp", "ping", "dig", "nslookup", "host"}
_WRAPPER_CMDS = {"bash", "sh", "zsh", "fish", "eval", "exec", "source", ".",
                 "xargs", "env", "command", "builtin", "sudo", "doas",
                 "nohup", "timeout", "nice", "time", "stdbuf", "setsid",
                 "watch", "parallel"}
_EDITOR_CMDS = {"vi", "vim", "nvim", "nano", "emacs", "code", "less",
                "more", "most", "view", "ed", "ex"}
_ARCHIVE_CMDS = {"tar", "unzip", "zip", "gzip", "gunzip", "7z", "rsync",
                 "make", "cmake", "ninja", "gradle", "mvn", "ant"}
_INTERPRETER_CMDS = {"awk", "gawk", "mawk", "perl", "ruby", "php", "lua",
                     "Rscript", "osascript", "deno", "bun"}


def _dispatch(ctx, argv):
    """Classify one segment's argv (redirects already removed).

    Returns (components, cd_target_or_sentinel). cd_target is the sentinel
    _NO_CD unless the command is cd.
    """
    if not argv:
        return [], _NO_CD
    raw_cmd = argv[0].value
    args = argv[1:]
    cmd = raw_cmd
    if "/" in raw_cmd:
        if raw_cmd in ("/bin/ls", "/usr/bin/ls", "/bin/cat", "/usr/bin/cat",
                       "/bin/pwd", "/usr/bin/pwd", "/bin/echo",
                       "/usr/bin/echo", "/usr/bin/python3", "/bin/python3",
                       "/usr/bin/python", "/usr/bin/node",
                       "/usr/local/bin/node", "/usr/bin/grep",
                       "/bin/grep", "/usr/bin/sed", "/bin/sed",
                       "/usr/bin/find", "/bin/find", "/usr/bin/head",
                       "/usr/bin/tail", "/usr/bin/tee", "/usr/bin/cp",
                       "/bin/cp", "/bin/mv", "/usr/bin/mv", "/bin/rm",
                       "/usr/bin/rm", "/usr/bin/git", "/usr/bin/npm",
                       "/usr/local/bin/npm", "/usr/bin/npx"):
            cmd = posixpath.basename(raw_cmd)
        elif raw_cmd.endswith("node_modules/.bin/jest") or \
                raw_cmd.endswith("node_modules/.bin/vitest"):
            return _h_js_test_runner(ctx, args, posixpath.basename(raw_cmd)), _NO_CD
        else:
            return [_unknown("running '%s' by path is not classified"
                             % raw_cmd)], _NO_CD
    if re.fullmatch(r"[A-Za-z_]\w*=.*", raw_cmd, re.S):
        return [_unknown("environment assignment prefix is not classified")], _NO_CD
    if cmd == "cd":
        components, new_cwd = _h_cd(ctx, args)
        return components, new_cwd
    if cmd == "ls":
        return _h_ls(ctx, args), _NO_CD
    if cmd == "pwd":
        return _h_pwd(ctx, args), _NO_CD
    if cmd == "tree":
        return _h_tree(ctx, args), _NO_CD
    if cmd == "find":
        return _h_find(ctx, args), _NO_CD
    if cmd == "cat":
        return _generic_reader("cat", "nbsETvAet",
                               long=("number", "number-nonblank",
                                     "squeeze-blank", "show-ends",
                                     "show-tabs", "show-nonprinting",
                                     "show-all", "help", "version"))(ctx, args), _NO_CD
    if cmd in ("head", "tail"):
        return _generic_reader(
            cmd, "qvfF", short_value="nc",
            long=("quiet", "verbose", "follow", "help", "version"),
            long_value=("lines", "bytes", "sleep-interval"),
            allow_dash_numbers=True)(ctx, args), _NO_CD
    if cmd in ("grep", "egrep", "fgrep"):
        return _h_grep(ctx, args, cmd), _NO_CD
    if cmd == "rg":
        return _h_rg(ctx, args), _NO_CD
    if cmd == "sed":
        return _h_sed(ctx, args), _NO_CD
    if cmd == "wc":
        return _generic_reader("wc", "lwcmL",
                               long=("lines", "words", "bytes", "chars",
                                     "max-line-length", "help",
                                     "version"))(ctx, args), _NO_CD
    if cmd in ("nl", "tac", "md5sum", "sha1sum", "sha256sum", "cksum",
               "rev", "strings"):
        return _generic_reader(cmd, "bhn",
                               long=("help", "version"))(ctx, args), _NO_CD
    if cmd == "sort":
        return _h_sort(ctx, args), _NO_CD
    if cmd in ("diff", "cmp"):
        if cmd == "cmp":
            return _generic_reader("cmp", "sl",
                                   long=("help", "version"))(ctx, args), _NO_CD
        return _h_diff(ctx, args), _NO_CD
    if cmd == "echo":
        return _h_echo(ctx, args), _NO_CD
    if cmd == "printf":
        return _h_printf(ctx, args), _NO_CD
    if cmd == "tee":
        return _h_tee(ctx, args), _NO_CD
    if cmd == "cp":
        return _h_cp(ctx, args, "cp"), _NO_CD
    if cmd == "install":
        return _h_cp(ctx, args, "install"), _NO_CD
    if cmd == "mv":
        return _h_mv(ctx, args), _NO_CD
    if cmd == "rm":
        return _h_rm(ctx, args), _NO_CD
    if cmd == "rmdir":
        return _h_rm(ctx, args), _NO_CD
    if cmd == "touch":
        return _h_touch(ctx, args), _NO_CD
    if cmd == "mkdir":
        return _h_mkdir(ctx, args), _NO_CD
    if cmd in ("chmod", "chown", "chgrp"):
        return _h_chmod(ctx, args, cmd), _NO_CD
    if cmd == "ln":
        return _h_ln(ctx, args), _NO_CD
    if cmd == "dd":
        return _h_dd(ctx, args), _NO_CD
    if cmd == "truncate":
        return _h_truncate(ctx, args), _NO_CD
    if cmd == "shred":
        return [_unknown("shred is not classified")], _NO_CD
    if cmd in ("patch", "apply"):
        if cmd == "apply":
            return [(EDIT, "apply; patch contents are not inspected "
                           "by the gate")], _NO_CD
        return _h_patch(ctx, args), _NO_CD
    if cmd == "git":
        return _h_git(ctx, args), _NO_CD
    if cmd in ("npm", "yarn", "pnpm"):
        return _h_npm(ctx, args, cmd), _NO_CD
    if cmd == "npx":
        return _h_npx(ctx, args), _NO_CD
    if cmd in ("vitest", "jest"):
        return _h_js_test_runner(ctx, args, cmd), _NO_CD
    if cmd == "pytest":
        return _h_pytest(ctx, args), _NO_CD
    if cmd in ("python", "python3"):
        return _h_python(ctx, args, cmd), _NO_CD
    if cmd == "node":
        return _h_node(ctx, args), _NO_CD
    if cmd == "cargo":
        words = [t.value for t in args]
        if words and words[0] == "test":
            return _run_tests("cargo test"), _NO_CD
        return [_unknown("cargo %s is not a recognized test run"
                         % (words[0] if words else ""))], _NO_CD
    if cmd == "go":
        words = [t.value for t in args]
        if words and words[0] == "test":
            return _run_tests("go test"), _NO_CD
        return [_unknown("go %s is not a recognized test run"
                         % (words[0] if words else ""))], _NO_CD
    if cmd in ("true", "false", ":"):
        return [_explore("no-op command '%s'" % cmd)], _NO_CD
    if cmd in ("which", "basename", "dirname", "realpath", "readlink",
               "stat", "file", "du", "df"):
        return [_explore("'%s' is exploration; the pack holds the tree"
                         % cmd)], _NO_CD
    if cmd in _NETWORK_CMDS:
        return [_unknown("'%s' uses the network and is not classified"
                         % cmd)], _NO_CD
    if cmd in _WRAPPER_CMDS:
        return [_unknown("'%s' wraps another command and is not classified"
                         % cmd)], _NO_CD
    if cmd in _EDITOR_CMDS:
        return [_unknown("'%s' is interactive and is not classified"
                         % cmd)], _NO_CD
    if cmd in _ARCHIVE_CMDS:
        return [_unknown("'%s' can write many files and is not classified"
                         % cmd)], _NO_CD
    if cmd in _INTERPRETER_CMDS:
        return [_unknown("'%s' runs arbitrary code and is not a recognized "
                         "edit pattern" % cmd)], _NO_CD
    return [_unknown("unrecognized command '%s'" % cmd)], _NO_CD


class _NoCd:
    pass


_NO_CD = _NoCd()


def _classify_segment(seg, resolver, cwd, stdin_pipe, sole_segment,
                      stdout_pipe=False):
    """Returns (components, cd_target_or__NO_CD)."""
    components = [_unknown(p) for p in seg.problems]
    tokens, error = _tokenize(seg.text)
    if error:
        components.append(_unknown("cannot parse command: %s" % error))
        return components, _NO_CD
    argv = []
    input_components = []
    write_components = []
    heredoc_bodies = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.kind == "word":
            argv.append(tok)
            i += 1
            continue
        if tok.kind == "herestring":
            components.append(_unknown("here-string is not classified"))
            i += 2  # skip its word as well
            continue
        if tok.kind == "heredoc":
            # Body assigned by classify() in operator order.
            i += 1
            continue
        # Redirect: target is the next word token.
        if i + 1 >= len(tokens) or tokens[i + 1].kind != "word":
            components.append(_unknown(
                "redirect '%s' with no target" % tok.op))
            i += 1
            continue
        target = tokens[i + 1]
        i += 2
        if tok.op in (">&", "<&"):
            if re.fullmatch(r"\d+|-", target.value):
                continue  # fd duplication or close, no file involved
            components.append(_unknown(
                "redirect '%s%s' is not classified" % (tok.op, target.value)))
            continue
        if tok.op == "<":
            input_components.append(resolver.read_component(
                target.value, cwd, target.glob))
            continue
        # >, >>, >|, <>, &>, &>> all write to the target.
        write_components.append(resolver.write_component(
            target.value, cwd, target.glob, verb="redirect writing to"))
    for delim, quoted, body in seg.heredocs:
        heredoc_bodies.append(body)
        if not quoted and re.search(r"\$\(|`|\$[A-Za-z_{]", body):
            components.append(_unknown(
                "unquoted heredoc '%s' would expand variables or commands"
                % delim))
    ctx = {
        "resolver": resolver,
        "cwd": cwd,
        "stdin_pipe": stdin_pipe,
        "stdout_pipe": stdout_pipe,
        "heredoc_bodies": heredoc_bodies,
        "has_write_redirect": bool(write_components),
        "input_components": input_components,
    }
    cmd_components, cd_target = _dispatch(ctx, argv)
    # For patch / git apply the input redirect is the patch itself, part of
    # the edit operation, not exploration of a non-edit file.
    argv_words = [t.value for t in argv]
    if argv_words and (posixpath.basename(argv_words[0]) in ("patch", "apply")
                       or argv_words[:2] == ["git", "apply"]):
        input_components = [
            (_NEUTRAL, r) if k in (EXPLORE, READ_EDIT) else (k, r)
            for k, r in input_components]
    is_cd = cd_target is not _NO_CD
    if is_cd and not sole_segment:
        # A cd prefix only sets the directory for later parts; it does not
        # make the whole command exploration.
        cmd_components = [c for c in cmd_components if c[0] != EXPLORE]
    components.extend(cmd_components)
    components.extend(input_components)
    components.extend(write_components)
    if not argv and not input_components and not write_components \
            and not heredoc_bodies and not components:
        components.append(_unknown("empty command part"))
    if heredoc_bodies and not argv:
        components.append(_unknown("heredoc with no command"))
    return components, cd_target


def classify(command, edit_files, test_files, repo_root="."):
    """Classify a proposed shell command.

    command: the proposed shell command string.
    edit_files: iterable of paths the model may edit (repo-relative or
        absolute).
    test_files: iterable of test file paths (never writable; a file on
        both lists is treated as a test file for writing).
    repo_root: repo root, ideally absolute so absolute paths inside the
        repo resolve; default "." treats absolute paths as outside.

    Returns a Classification(kind, reason). Never raises on bad shell
    syntax; unparseable input is UNKNOWN.
    """
    if not isinstance(command, str):
        raise TypeError("command must be a string")
    resolver = _Resolver(list(edit_files or []), list(test_files or []),
                         repo_root)
    if not command.strip():
        return Classification(UNKNOWN, "empty command")
    text, heredocs, unterminated = _extract_heredocs(command)
    segments = _split_segments(text)
    if not segments:
        return Classification(UNKNOWN, "empty command")
    # Assign heredoc bodies to segments in operator order.
    heredoc_iter = iter(heredocs)
    for seg in segments:
        tokens, _err = _tokenize(seg.text)
        for tok in tokens:
            if tok.kind == "heredoc":
                try:
                    seg.heredocs.append(next(heredoc_iter))
                except StopIteration:
                    seg.problems.append("heredoc body not found")
    components = []
    if unterminated:
        components.append(_unknown("unterminated heredoc"))
    persistent_cwd = "."
    pipeline_base_cwd = "."
    for idx, seg in enumerate(segments):
        if seg.sep_before in ("|", "|&"):
            cwd = pipeline_base_cwd
            stdin_pipe = True
        else:
            cwd = persistent_cwd
            pipeline_base_cwd = persistent_cwd
            stdin_pipe = False
        next_sep = segments[idx + 1].sep_before \
            if idx + 1 < len(segments) else None
        seg_components, cd_target = _classify_segment(
            seg, resolver, cwd, stdin_pipe,
            sole_segment=len(segments) == 1,
            stdout_pipe=next_sep in ("|", "|&"))
        components.extend(seg_components)
        if cd_target is not _NO_CD:
            # A cd inside a pipeline does not persist past the pipeline.
            if seg.sep_before not in ("|", "|&") and \
                    next_sep not in ("|", "|&"):
                persistent_cwd = cd_target
    return _combine(components)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(64, "%s: error: %s\n" % (self.prog, message))


def main(argv=None):
    parser = _Parser(
        prog="command_gate.py",
        description="Classify a proposed shell command as EXPLORE, "
                    "READ_EDIT, EDIT, EDIT_FORBIDDEN, RUN_TESTS, SUBMIT "
                    "or UNKNOWN.",
        epilog="Exit codes: 0 allowed (READ_EDIT, EDIT, RUN_TESTS, "
               "SUBMIT), 2 EXPLORE, 3 EDIT_FORBIDDEN, 4 UNKNOWN, "
               "64 usage error.")
    parser.add_argument("--edit", action="append", default=[],
                        metavar="FILE",
                        help="a file the model may edit (repeatable)")
    parser.add_argument("--test", action="append", default=[],
                        metavar="FILE",
                        help="a test file, never writable (repeatable)")
    parser.add_argument("--repo-root", default=".", metavar="DIR",
                        help="repo root, ideally absolute (default '.')")
    parser.add_argument("--command", default=None,
                        help="the command to classify (alternative to the "
                             "positional argument)")
    parser.add_argument("--json", action="store_true",
                        help="print a JSON object instead of CLASS: reason")
    parser.add_argument("command_parts", nargs="*",
                        help="the command to classify, as one quoted string")
    args = parser.parse_args(argv)
    if args.command is not None and args.command_parts:
        parser.error("give the command once, not both --command and "
                     "positional")
    command = args.command
    if command is None:
        command = " ".join(args.command_parts)
    if not command:
        parser.error("no command given")
    result = classify(command, args.edit, args.test, args.repo_root)
    if args.json:
        print(json.dumps({"class": result.kind, "reason": result.reason,
                          "allowed": result.allowed}))
    else:
        print(str(result))
    return EXIT_CODES.get(result.kind, 0)


if __name__ == "__main__":
    sys.exit(main())
