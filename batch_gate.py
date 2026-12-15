#!/usr/bin/env python3
"""Gate a kernel folder before upload: no leaks, no secrets, no git.

Usage:
    python3 batch_gate.py kernel_folder/ --config gate.json

Exit codes: 0 = clean
Exit codes: 1 = findings, printed one per line
Exit codes: 2 = the gate itself could not run (bad folder, bad
config), which must never look like a pass

Task-specific patterns come from the config file, so the sealed
list never has to live in this script and each batch can carry
its own config. The config is required, and a config with no
patterns at all is an error unless it explicitly turns the
built-in checks on: a gate that checks nothing is worse than no
gate, because it prints clean.

    {
      "forbidden_path_patterns": ["**/hidden_tests/**", "*vault*"],
      "sealed_task_ids": ["task-id-one", "task-id-two"],
      "sealed_id_patterns": ["sealed-[0-9]+"],
      "forbidden_content_patterns": ["hidden test", "vault answer"],
      "secret_patterns": ["AKIA[0-9A-Z]{16}", "-----BEGIN .*PRIVATE KEY"],
      "max_file_bytes": 10485760,
      "use_builtin_checks": true
    }

Checks, for every entry under the folder:

- git history: any .git entry, file or directory, at any depth,
  in any letter case. Its contents aren't scanned further; its
  presence is the finding. The built-in checks also flag .hg
  and .svn history the same way.
- forbidden paths: the relative path matches a
  forbidden_path_patterns glob (fnmatch, with ** treated as *).
  Matching ignores letter case and common lookalike letters, so
  Hidden_Tests doesn't slip past a hidden_tests pattern. This
  is the hidden-test-path check.
- sealed task ids: a literal id from sealed_task_ids appears in
  the relative path or in file content, or a sealed_id_patterns
  regex matches the path or the content. Literal ids match
  ignoring letter case.
- forbidden content and secrets: the regexes run against the
  path as well as the content, so a secret used as a filename
  is still a finding.
- built-in secret shapes (on unless use_builtin_checks is
  false): common token shapes a config might forget, such as
  cloud access keys, GitHub tokens, JWTs, bearer headers,
  private key headers, credentialed connection strings, and
  quoted password assignments. Plus sensitive filenames such
  as .env, id_rsa, and *.pem, whose contents may hold a secret
  in a shape no pattern knows. Turning the built-ins off
  restores the old config-only behavior.
- symlinks: any symlink is a finding and is never followed,
  since it can pull files from outside the folder into an
  upload. Other non-regular files (FIFOs, sockets, devices)
  are findings too, instead of being silently skipped.
- oversized files: a file over max_file_bytes (default 10 MB)
  is a finding instead of being skipped, so nothing goes up
  unscanned. Raise the limit in config if a legit file needs it.
- archives: zip, tar, and gzip files are opened and their
  member names and contents scanned too (two levels deep, with
  size and member-count caps; anything over a cap is a finding,
  not a skip). A deflated zip used to hide plaintext from the
  raw byte scan.
- an empty folder is a finding; uploading nothing is a mistake,
  not a clean batch.

Content isn't scanned only as written. Each file and path is
also scanned in normalized forms, because a leak doesn't stop
being a leak when it's encoded: Unicode normalization (fullwidth
letters fold back), lookalike-letter folding, zero-width and
NUL removal (which also exposes UTF-16 text), JSON and HTML
escape decoding, percent-decoding, a squashed form with
whitespace and quotes removed (catches ids split across lines
or built by string concatenation), base64 and hex blobs decoded
and rescanned, reversed sealed ids, and a rot13 form. Findings
from these forms name the form, for example (form=decoded).

Findings never echo the matched secret or sealed id, in any
form: a path component that carries one is printed as [sealed]
or [secret], and control characters in names are escaped so a
crafted filename can't forge extra finding lines. The gate's
own output is safe to paste into a log or a doc. Keep the
config itself outside the upload folder: it contains the sealed
ids, and if it sits inside, the gate will flag it, correctly.

Content is read as bytes and decoded with errors ignored, so
binary files are scanned too rather than skipped. Regexes are
Python re syntax, compiled case-insensitive and multiline, and
run over the whole text, so a pattern can span lines if it says
so. Path globs match the whole relative path and each path
component, so "*vault*" catches a vault directory at any depth.

If the config configures no sealed ids and no sealed patterns,
the CLI warns on stderr: the gate can't flag ids it wasn't
told about, and a silent clean would overclaim.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import codecs
import fnmatch
import gzip
import html
import io
import itertools
import json
import os
import re
import sys
import tarfile
import unicodedata
import urllib.parse
import zipfile
from pathlib import Path

CONFIG_KEYS = {
    "forbidden_path_patterns", "sealed_task_ids",
    "sealed_id_patterns", "forbidden_content_patterns",
    "secret_patterns", "max_file_bytes", "use_builtin_checks",
}
DEFAULT_MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 1000
MAX_ARCHIVE_DEPTH = 2

# Common secret shapes, for configs that forget one. Each entry
# is (name, regex). These are shapes, not real values.
BUILTIN_SECRET_PATTERNS = [
    ("aws_access_key", r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}"),
    ("github_token",
     r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{36,}"
     r"|github_pat_[A-Za-z0-9_]{20,})"),
    ("jwt",
     r"(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{8,}"
     r"\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}"),
    ("bearer_header", r"\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    ("basic_auth_header",
     r"\bbasic\s+(?=[A-Za-z0-9+/=]*[0-9+/=])"
     r"[A-Za-z0-9+/]{12,}={0,2}"),
    ("private_key_header", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("slack_token", r"(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{10,}"),
    ("api_key_sk", r"(?<![A-Za-z0-9])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"),
    ("google_api_key", r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}"),
    ("credentialed_url",
     r"://[^\s/:@]+:[^\s/@]+@"),
    ("credential_assignment",
     r"\b(?:password|passwd|secret|api[_-]?key|access[_-]?token"
     r"|auth[_-]?token)\s*[:=]\s*(?:'[^']{4,}'|\"[^\"]{4,}\")"),
    ("credential_env_line",
     r"(?-i:^[ \t]*(?:export[ \t]+)?[A-Z0-9_]*"
     r"(?:PASSWORD|SECRET|TOKEN|API_KEY)[A-Z0-9_]*[ \t]*=[ \t]*\S+)"),
]
BUILTIN_SECRET_RE = [(name, re.compile(pattern, re.IGNORECASE
                                        | re.MULTILINE))
                     for name, pattern in BUILTIN_SECRET_PATTERNS]

SENSITIVE_BASENAMES = {
    ".env", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    "credentials.json", ".npmrc", ".pypirc", ".netrc",
}
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore")
VCS_NAMES = {".git", ".hg", ".svn"}

# Lookalike letters that render like ASCII ones. Folding these
# in a scan copy catches ids hidden behind a Cyrillic or Greek
# twin; the file itself is never modified.
HOMOGLYPHS = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x",
    "у": "y", "і": "i", "ј": "j", "ѕ": "s", "һ": "h", "ԁ": "d",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H",
    "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "ο": "o", "ν": "v", "ρ": "p", "τ": "t", "υ": "u", "χ": "x",
    "Α": "A", "Β": "B", "Ε": "E", "Η": "H", "Ι": "I", "Κ": "K",
    "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X",
    "Ζ": "Z",
}


def load_config(data):
    """Compiled config dict from parsed JSON. Raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise ValueError("unknown config keys: "
                         + ", ".join(unknown) + " (allowed: "
                         + ", ".join(sorted(CONFIG_KEYS)) + ")")
    config = {}
    for key in ("forbidden_path_patterns", "sealed_task_ids",
                "sealed_id_patterns", "forbidden_content_patterns",
                "secret_patterns"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(
                isinstance(item, str) and item for item in value):
            raise ValueError(f"{key} must be a list of non-empty "
                             "strings")
        config[key] = value
    builtin = data.get("use_builtin_checks", True)
    if not isinstance(builtin, bool):
        raise ValueError("use_builtin_checks must be true or false")
    config["use_builtin_checks"] = builtin
    if not any(config[key] for key in
               ("forbidden_path_patterns", "sealed_task_ids",
                "sealed_id_patterns", "forbidden_content_patterns",
                "secret_patterns")) \
            and data.get("use_builtin_checks") is not True:
        raise ValueError(
            "config defines no patterns; a gate that checks "
            "nothing must not print clean. Add at least one of: "
            + ", ".join(sorted(CONFIG_KEYS
                               - {"max_file_bytes",
                                  "use_builtin_checks"}))
            + ", or set use_builtin_checks to true")
    for key in ("sealed_id_patterns", "forbidden_content_patterns",
                "secret_patterns"):
        compiled = []
        for index, pattern in enumerate(config[key]):
            try:
                compiled.append(re.compile(
                    pattern, re.IGNORECASE | re.MULTILINE))
            except re.error as error:
                raise ValueError(f"{key}[{index}] is not a valid "
                                 f"regex: {error}")
        config[key + "_re"] = compiled
    limit = data.get("max_file_bytes", DEFAULT_MAX_FILE_BYTES)
    if not isinstance(limit, int) or isinstance(limit, bool) \
            or limit <= 0:
        raise ValueError("max_file_bytes must be a positive integer")
    config["max_file_bytes"] = limit
    return config


def _fold(text):
    """Scan-copy fold: NFKC, lookalikes, invisible chars out."""
    if text.isascii():
        # NFKC and lookalike folding can't change ASCII, and
        # the only invisible ASCII char worth dropping is NUL.
        # This keeps near-limit files fast.
        return text.replace("\x00", "")
    text = unicodedata.normalize("NFKC", text)
    out = []
    for char in text:
        if char == "\x00" or unicodedata.category(char) == "Cf":
            continue
        out.append(HOMOGLYPHS.get(char, char))
    return "".join(out)


def _unescape(text):
    """Decode common escape layers: HTML, percent, JSON, hex."""
    if "&" in text:
        text = html.unescape(text)
    if "%" in text:
        for _ in range(2):
            decoded = urllib.parse.unquote(text)
            if decoded == text:
                break
            text = decoded
    if "\\" in text:
        text = re.sub(r"\\u([0-9a-fA-F]{4})",
                      lambda m: chr(int(m.group(1), 16)), text)
        text = re.sub(r"\\x([0-9a-fA-F]{2})",
                      lambda m: chr(int(m.group(1), 16)), text)
        text = text.replace("\\/", "/")
    return text


def _squash(text):
    """Remove whitespace and string-building punctuation.

    Catches ids split across lines and secrets assembled by
    concatenation, at the cost of joining unrelated words; the
    patterns are long enough that joins don't false-fire in
    practice.
    """
    return re.sub(r"[\s'\"`+\\]", "", text)


def _decoded_blobs(text):
    """Decoded base64 and hex blobs found in text, joined.

    Only blobs that decode to mostly printable text are kept,
    and the count and size are capped so a huge file can't make
    the gate do unbounded work.
    """
    pieces = []
    tokens = itertools.islice(
        re.finditer(r"[A-Za-z0-9+/=_-]{16,8192}", text), 200)
    for match in tokens:
        token = match.group(0)
        candidates = []
        if re.fullmatch(r"[0-9a-fA-F]+", token) \
                and len(token) % 2 == 0 and len(token) >= 32:
            try:
                candidates.append(bytes.fromhex(token))
            except ValueError:
                pass
        padded = token.rstrip("=")
        padded += "=" * (-len(padded) % 4)
        try:
            candidates.append(base64.b64decode(
                padded.translate(str.maketrans("-_", "+/"))))
        except (binascii.Error, ValueError):
            pass
        for raw in candidates:
            decoded = raw.decode("utf-8", errors="ignore")
            if len(decoded) < 4:
                continue
            printable = sum(1 for char in decoded
                            if char.isprintable()
                            or char in "\n\t")
            if printable / len(decoded) >= 0.9:
                pieces.append(decoded)
                break
    return "\n".join(pieces)


def _forms(text):
    """Ordered (name, scan-copy) forms of a text or path."""
    normalized = _fold(_unescape(_fold(text)))
    decoded = _decoded_blobs(normalized)
    forms = [("raw", text), ("normalized", normalized),
             ("squashed", _squash(normalized))]
    if decoded:
        forms.append(("decoded", _fold(decoded)))
        deeper = _decoded_blobs(decoded)
        if deeper:
            forms.append(("decoded_twice", _fold(deeper)))
    forms.append(("rot13", codecs.decode(normalized, "rot_13")))
    # Drop forms identical to an earlier one (plain ASCII text
    # normalizes to itself), so big files aren't rescanned for
    # nothing.
    seen = set()
    unique = []
    for name, form in forms:
        if form not in seen:
            seen.add(form)
            unique.append((name, form))
    return unique


class _Scanner:
    """Holds config and findings; scans paths and texts."""

    def __init__(self, config):
        self.config = config
        self.sealed = config["sealed_task_ids"]
        self.findings = []
        # (label, category, pattern index) already reported from
        # a non-raw form, so one encoded secret is one finding.
        self._form_hits = set()
        # (label, line) where a config secret already fired, so
        # the built-in twin doesn't double-report the same line.
        self._secret_lines = set()

    def shown(self, label):
        """Label safe to print: no sealed id, secret, or controls."""
        parts = []
        for part in label.split("/"):
            parts.append(self._shown_part(part))
        return "/".join(parts)

    def _shown_part(self, part):
        if self._literal_hit(part) or self._pattern_hit(
                part, "sealed_id_patterns"):
            return "[sealed]"
        if self._pattern_hit(part, "secret_patterns") or (
                self.config["use_builtin_checks"]
                and self._builtin_hit(part)):
            cleaned = part
            for pattern in self.config["secret_patterns_re"]:
                cleaned = pattern.sub("[secret]", cleaned)
            for _name, pattern in BUILTIN_SECRET_RE:
                cleaned = pattern.sub("[secret]", cleaned)
            if cleaned == part:
                # The match only shows in an encoded form; don't
                # print the component at all.
                return "[secret]"
            part = cleaned
        return "".join(
            char if 32 <= ord(char) != 127
            else f"\\x{ord(char):02x}" for char in part)

    def _literal_hit(self, text, forms=None):
        for _name, form in forms or _forms(text):
            folded = form.casefold()
            for sealed_id in self.sealed:
                if sealed_id.casefold() in folded or \
                        sealed_id[::-1].casefold() in folded:
                    return True
        return False

    def _pattern_hit(self, text, key, forms=None):
        patterns = self.config[key + "_re"]
        return any(pattern.search(form)
                   for _name, form in forms or _forms(text)
                   for pattern in patterns)

    def _builtin_hit(self, text, forms=None):
        return any(pattern.search(form)
                   for _name, form in forms or _forms(text)
                   for _name2, pattern in BUILTIN_SECRET_RE)

    def scan_path(self, rel):
        """Path-level checks for one relative path or member name."""
        shown = self.shown(rel)
        match = _path_matches(rel,
                              self.config["forbidden_path_patterns"])
        if match is not None:
            self.findings.append(
                f"forbidden_path: {shown} "
                f"(forbidden_path_patterns[{match}])")
        if self.config["use_builtin_checks"]:
            base = rel.rsplit("/", 1)[-1].casefold()
            if base in SENSITIVE_BASENAMES \
                    or base.startswith(".env.") \
                    or base.endswith(SENSITIVE_SUFFIXES):
                self.findings.append(
                    f"sensitive_filename: {shown} "
                    "(built-in check; set use_builtin_checks "
                    "false to skip)")
        forms = _forms(rel)
        if self._literal_hit(rel, forms):
            self.findings.append(f"sealed_task_id_in_path: {shown}")
        for key, category in (
                ("sealed_id_patterns", "sealed_id_pattern_in_path"),
                ("forbidden_content_patterns",
                 "forbidden_content_in_path"),
                ("secret_patterns", "secret_in_path")):
            for index, pattern in enumerate(self.config[key + "_re"]):
                if any(pattern.search(form)
                       for _name, form in forms):
                    self.findings.append(
                        f"{category}: {shown} ({key}[{index}])")
        if self.config["use_builtin_checks"]:
            for name, pattern in BUILTIN_SECRET_RE:
                if any(pattern.search(form)
                       for _name, form in forms):
                    self.findings.append(
                        f"builtin_secret_in_path: {shown} ({name})")

    def scan_text(self, label, text):
        """Content checks for one file or archive member."""
        shown = self.shown(label)
        for form_name, form in _forms(text):
            self._scan_form(label, shown, form_name, form)

    def _scan_form(self, label, shown, form_name, form):
        raw = form_name == "raw"
        folded = form.casefold()
        for sealed_id in self.sealed:
            needle = sealed_id.casefold()
            reversed_needle = sealed_id[::-1].casefold()
            starts = [m.start() for m in
                      re.finditer(re.escape(needle), folded)]
            starts += [m.start() for m in
                       re.finditer(re.escape(reversed_needle),
                                   folded)]
            if not starts:
                continue
            if raw:
                for start in sorted(set(starts)):
                    line = form.count("\n", 0, start) + 1
                    self._add(label, "sealed_task_id", None,
                              f"sealed_task_id: {shown}:{line}",
                              raw_line=line)
            else:
                self._add(label, "sealed_task_id", None,
                          f"sealed_task_id: {shown} "
                          f"(form={form_name})")
            break
        for key, category in (
                ("sealed_id_patterns", "sealed_id_pattern"),
                ("forbidden_content_patterns", "forbidden_content"),
                ("secret_patterns", "secret")):
            for index, pattern in enumerate(self.config[key + "_re"]):
                self._scan_pattern(label, shown, form_name, form,
                                   category, index,
                                   f"{key}[{index}]", pattern)
        if self.config["use_builtin_checks"]:
            for name, pattern in BUILTIN_SECRET_RE:
                self._scan_pattern(label, shown, form_name, form,
                                   "builtin_secret", name, name,
                                   pattern)

    def _scan_pattern(self, label, shown, form_name, form,
                      category, index, detail, pattern):
        if form_name != "raw":
            if not pattern.search(form):
                return
            matches = []
        else:
            matches = list(pattern.finditer(form))
            if not matches:
                return
        if form_name == "raw":
            lines = sorted({form.count("\n", 0, m.start()) + 1
                            for m in matches})
            for line in lines:
                if category == "builtin_secret" and \
                        (label, line) in self._secret_lines:
                    continue
                self._add(label, category, index,
                          f"{category}: {shown}:{line} ({detail})",
                          raw_line=line)
        else:
            if category == "builtin_secret" and any(
                    key[0] == label and key[1] == "secret"
                    for key in self._form_hits):
                return
            self._add(label, category, index,
                      f"{category}: {shown} (form={form_name}, "
                      f"{detail})")

    def _add(self, label, category, index, finding, raw_line=None):
        if raw_line is not None:
            if category == "secret":
                self._secret_lines.add((label, raw_line))
            key = (label, category, index, raw_line)
        else:
            key = (label, category, index)
            # A raw hit for the same category and pattern already
            # covers this file; don't repeat it per form.
            if any(existing[0] == label
                   and existing[1] == category
                   and existing[2] == index
                   for existing in self._form_hits):
                return
        if key in self._form_hits:
            return
        self._form_hits.add(key)
        self.findings.append(finding)


def _path_matches(rel_posix, patterns):
    # Match on the folded, casefolded path so letter case and
    # lookalike letters don't dodge a glob.
    folded = _fold(_unescape(rel_posix)).casefold()
    parts = folded.split("/")
    for index, pattern in enumerate(patterns):
        glob = _fold(pattern).casefold().replace("**", "*")
        # "**/hidden_tests/**" must also match at the folder root,
        # where there is no leading component for the first star.
        variants = {glob, glob.removeprefix("*/"),
                    glob.removesuffix("/*"),
                    glob.removeprefix("*/").removesuffix("/*")}
        if any(fnmatch.fnmatch(folded, variant)
               or fnmatch.fnmatch(folded, "*/" + variant)
               or any(fnmatch.fnmatch(part, variant)
                      for part in parts)
               for variant in variants):
            return index
    return None


def _is_archive(data):
    if data[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"):
        return "zip"
    if data[:2] == b"\x1f\x8b":
        return "gzip"
    if len(data) > 262 and data[257:262] == b"ustar":
        return "tar"
    return None


def _scan_archive(scanner, label, data, depth, budget):
    """Scan archive members. budget is a one-item list of bytes
    left to scan across the whole folder, so nested archives
    can't expand without bound."""
    kind = _is_archive(data)
    if kind is None or depth > MAX_ARCHIVE_DEPTH:
        return
    shown = scanner.shown(label)
    limit = scanner.config["max_file_bytes"]
    try:
        if kind == "gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
                inner = handle.read(limit + 1)
            if len(inner) > limit:
                scanner.findings.append(
                    f"unscanned_large_archive_member: {shown} "
                    "decompresses past max_file_bytes")
                return
            budget[0] -= len(inner)
            if budget[0] < 0:
                scanner.findings.append(
                    f"unscanned_archive: {shown} (archive scan "
                    "budget spent; split it or raise "
                    "max_file_bytes)")
                return
            scanner.scan_text(label + "!gzip-content",
                              inner.decode("utf-8",
                                           errors="ignore"))
            _scan_archive(scanner, label + "!gzip-content",
                          inner, depth + 1, budget)
            return
        members = []  # (name, size, read callable or None)
        if kind == "zip":
            archive = zipfile.ZipFile(io.BytesIO(data))
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                scanner.findings.append(
                    f"unscanned_archive: {shown} has "
                    f"{len(infos)} members, over the "
                    f"{MAX_ARCHIVE_MEMBERS} cap")
                return
            for info in infos:
                if info.is_dir():
                    members.append((info.filename, 0, None))
                elif info.flag_bits & 0x1:
                    members.append((info.filename, -1, None))
                else:
                    members.append(
                        (info.filename, info.file_size,
                         lambda info=info: archive.read(info)))
        else:  # tar
            archive = tarfile.open(fileobj=io.BytesIO(data),
                                   mode="r:")
            infos = archive.getmembers()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                scanner.findings.append(
                    f"unscanned_archive: {shown} has "
                    f"{len(infos)} members, over the "
                    f"{MAX_ARCHIVE_MEMBERS} cap")
                return
            for info in infos:
                if info.issym() or info.islnk():
                    members.append((info.name, -2, None))
                elif info.isfile():
                    def read_member(info=info):
                        handle = archive.extractfile(info)
                        return handle.read(limit + 1) \
                            if handle else b""
                    members.append((info.name, info.size,
                                    read_member))
                else:
                    members.append((info.name, 0, None))
        for name, size, reader in members:
            member_label = f"{label}!{name}"
            scanner.scan_path(member_label)
            if size == -1:
                scanner.findings.append(
                    f"unscanned_archive_member: "
                    f"{scanner.shown(member_label)} is encrypted; "
                    "the gate can't read it")
                continue
            if size == -2:
                scanner.findings.append(
                    f"archive_link: {scanner.shown(member_label)} "
                    "(link members aren't followed)")
                continue
            if reader is None:
                continue
            if size > limit:
                scanner.findings.append(
                    f"unscanned_large_archive_member: "
                    f"{scanner.shown(member_label)} is {size} "
                    "bytes, over max_file_bytes")
                continue
            budget[0] -= size
            if budget[0] < 0:
                scanner.findings.append(
                    f"unscanned_archive: {shown} (archive scan "
                    "budget spent; split it or raise "
                    "max_file_bytes)")
                return
            try:
                inner = reader()
            except (OSError, RuntimeError, zipfile.BadZipFile,
                    tarfile.TarError) as error:
                scanner.findings.append(
                    f"unreadable_archive_member: "
                    f"{scanner.shown(member_label)} "
                    f"({type(error).__name__})")
                continue
            scanner.scan_text(member_label,
                              inner.decode("utf-8",
                                           errors="ignore"))
            _scan_archive(scanner, member_label, inner,
                          depth + 1, budget)
    except (OSError, EOFError, zipfile.BadZipFile,
            tarfile.TarError) as error:
        scanner.findings.append(
            f"unreadable_archive: {shown} "
            f"({type(error).__name__}; it looks like an archive "
            "but won't open, so it isn't scanned)")


def check_folder(folder, config):
    """Findings for a folder, as a list of strings. Empty is clean.

    Pure apart from reading the folder. config comes from
    load_config().
    """
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"not a directory: {folder}")
    scanner = _Scanner(config)
    budget = [4 * config["max_file_bytes"]]
    files_seen = 0

    def walk(directory, prefix):
        nonlocal files_seen
        try:
            entries = sorted(os.scandir(directory),
                             key=lambda entry: entry.name)
        except OSError as error:
            scanner.findings.append(
                f"unreadable_directory: "
                f"{scanner.shown(prefix or '.')} "
                f"({error.strerror or type(error).__name__})")
            return
        for entry in entries:
            rel = f"{prefix}/{entry.name}" if prefix else entry.name
            shown = scanner.shown(rel)
            component = entry.name.rstrip(". ").casefold()
            if component in VCS_NAMES and (
                    component == ".git"
                    or config["use_builtin_checks"]):
                category = "git_history" if component == ".git" \
                    else "vcs_history"
                scanner.findings.append(
                    f"{category}: {shown} "
                    "(remove it; history can carry anything)")
                continue
            if entry.is_symlink():
                scanner.findings.append(
                    f"symlink: {shown} "
                    "(not followed; replace with a real "
                    "file or remove it)")
                continue
            scanner.scan_path(rel)
            if entry.is_dir(follow_symlinks=False):
                walk(Path(entry.path), rel)
                continue
            if not entry.is_file(follow_symlinks=False):
                scanner.findings.append(
                    f"special_file: {shown} "
                    "(not a regular file; remove it before "
                    "upload)")
                continue
            files_seen += 1
            try:
                size = entry.stat(follow_symlinks=False).st_size
            except OSError as error:
                scanner.findings.append(
                    f"unreadable_file: {shown} "
                    f"({error.strerror or type(error).__name__})")
                continue
            if size > config["max_file_bytes"]:
                scanner.findings.append(
                    f"unscanned_large_file: {shown} is {size} "
                    f"bytes, over max_file_bytes="
                    f"{config['max_file_bytes']}; raise the limit "
                    "in config to scan it, do not upload it "
                    "unscanned")
                continue
            try:
                data = Path(entry.path).read_bytes()
            except OSError as error:
                scanner.findings.append(
                    f"unreadable_file: {shown} "
                    f"({error.strerror or type(error).__name__})")
                continue
            scanner.scan_text(rel, data.decode("utf-8",
                                               errors="ignore"))
            _scan_archive(scanner, rel, data, 1, budget)

    walk(root, "")
    if files_seen == 0 and not scanner.findings:
        scanner.findings.append("empty_folder: no files to upload")
    return scanner.findings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check a kernel folder before upload: no "
                    "forbidden paths, sealed task ids, secrets, "
                    "or git history. Patterns come from --config.")
    parser.add_argument("folder", help="kernel folder to check")
    parser.add_argument("--config", required=True,
                        help="JSON config with the patterns to "
                             "enforce (keep it outside the folder)")
    args = parser.parse_args(argv)
    try:
        config = load_config(json.loads(
            Path(args.config).read_text(encoding="utf-8")))
        findings = check_folder(args.folder, config)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not config["sealed_task_ids"] \
            and not config["sealed_id_patterns"]:
        print("warning: no sealed_task_ids or sealed_id_patterns "
              "configured; this gate can't flag task ids it "
              "wasn't told about", file=sys.stderr)
    if not config["secret_patterns"] \
            and not config["use_builtin_checks"]:
        print("warning: no secret_patterns configured and "
              "built-in checks are off; secrets won't be "
              "flagged", file=sys.stderr)
    shown_folder = _Scanner(config).shown(args.folder)
    for finding in findings:
        print(finding)
    if findings:
        print(f"batch_gate: {len(findings)} finding(s) in "
              f"{shown_folder}; do not upload")
        return 1
    print(f"batch_gate: clean: {shown_folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
