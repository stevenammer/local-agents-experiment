#!/usr/bin/env python3
"""Flag training candidates that look like hidden task material.

Run the tests with: python3 -m unittest test_firewall_check -v

Synthetic-data tool for keeping future training data from leaking
the hidden tasks. It compares every "training candidate" hunk
against every "task" hunk on three signals and flags a pair when any
signal meets its threshold:

- normalized token overlap: code tokens with comments and string
  contents removed, keywords and numbers kept, and every other
  identifier replaced by a placeholder in order of first appearance
  (id1, id2, ...). Renaming variables therefore does not hide a
  copy, and reordering lines does not either, because overlap is a
  multiset containment: shared tokens over the smaller token count.
- shared symbol names: function and class names supplied in the
  metadata, compared case-insensitively, scored the same way.
- shared commit-message phrases: word n-grams of the commit
  message, scored the same way. A message shorter than the phrase
  length counts as one whole phrase.

Each hunk is a dict like {"id": ..., "code": "...",
"commit_message": "...", "symbols": [...]}, or a plain code string.
Metadata may also sit in a nested "metadata" dict. The keys "text"
and "hunk" are accepted instead of "code", and "message" instead of
"commit_message". Missing metadata is fine; that signal just scores
zero.

Thresholds are arguments, not constants buried in the code. The
defaults are starting points for a human to tune, not a verdict:
a flag means "look at this pair", never "this is proven leakage",
and no flag does not prove a candidate is clean. Short hunks are
the weak spot, because a five-token hunk can share all five tokens
with unrelated code; min_tokens lets the caller ignore token
overlap below a size where it means anything.

Python 3.10, standard library only, no network, no subprocess.
"""

from __future__ import annotations

import keyword
import re
from collections import Counter

# Words that carry structure rather than identity. Python keywords
# plus common words from other languages, so a hunk in any of them
# keeps its shape while its names are placeholdered away.
STRUCTURE_WORDS = frozenset(keyword.kwlist) | {
    "fn", "func", "function", "let", "mut", "var", "const", "void",
    "int", "float", "double", "char", "bool", "boolean", "string",
    "public", "private", "protected", "static", "final", "new",
    "this", "self", "super", "null", "nil", "true", "false",
    "struct", "enum", "impl", "interface", "package", "namespace",
    "using", "typeof", "sizeof", "switch", "case", "default",
}

_TOKEN_RE = re.compile(
    r"#[^\n]*"                      # hash comment
    r"|//[^\n]*"                    # slash comment
    r"|/\*.*?\*/"                   # block comment
    r"|\"\"\"(.*?)\"\"\"|'''(.*?)'''"  # triple-quoted string
    r"|\"(?:\\.|[^\"\\])*\""        # double-quoted string
    r"|'(?:\\.|[^'\\])*'"           # single-quoted string
    r"|[A-Za-z_][A-Za-z0-9_]*"      # identifier or keyword
    r"|[0-9]+(?:\.[0-9]+)?"         # number
    r"|==|!=|<=|>=|->|=>|\+=|-=|\*=|/=|&&|\|\||::"  # two-char ops
    r"|[^\s]",                      # any other single character
    re.DOTALL,
)
_WORD_RE = re.compile(r"[a-z0-9]+")


def normalize_tokens(code):
    """Code tokens with identity stripped but shape kept.

    Comments vanish, string contents become the placeholder "str",
    keywords and structure words stay, numbers stay, operators stay,
    and every other identifier becomes id1, id2, ... in order of
    first appearance. Two hunks that differ only by renaming get
    identical token lists.
    """
    if not isinstance(code, str):
        raise ValueError(f"code must be a string: {code!r}")
    tokens = []
    placeholders = {}
    for match in _TOKEN_RE.finditer(code):
        token = match.group(0)
        if token.startswith(("#", "//", "/*")):
            continue
        if token[0] in "\"'":
            tokens.append("str")
        elif token[0].isalpha() or token[0] == "_":
            if token in STRUCTURE_WORDS:
                tokens.append(token)
            else:
                if token not in placeholders:
                    placeholders[token] = f"id{len(placeholders) + 1}"
                tokens.append(placeholders[token])
        else:
            tokens.append(token)
    return tokens


def containment(left, right):
    """Multiset overlap: shared items over the smaller count.

    1.0 means the smaller side is entirely contained in the larger,
    which is the right shape for "is this candidate copied from
    that task" even when one hunk is longer. Empty on either side
    scores 0.0, because no evidence is not a match.
    """
    if not left or not right:
        return 0.0
    shared = sum((Counter(left) & Counter(right)).values())
    return shared / min(len(left), len(right))


def message_phrases(message, phrase_length=4):
    """Word n-grams of a commit message, lowercased.

    A message with fewer words than the phrase length is one whole
    phrase, so short messages can still match exactly.
    """
    if phrase_length < 1:
        raise ValueError(f"phrase_length must be positive: {phrase_length!r}")
    words = _WORD_RE.findall(message.lower()) if isinstance(message, str) else []
    if not words:
        return []
    if len(words) <= phrase_length:
        return [" ".join(words)]
    return [" ".join(words[i:i + phrase_length])
            for i in range(len(words) - phrase_length + 1)]


def _hunk_parts(hunk):
    """Pull (id, code, commit_message, symbols) out of one hunk."""
    if isinstance(hunk, str):
        return None, hunk, "", []
    if not isinstance(hunk, dict):
        raise ValueError(f"hunk must be a string or dict: {hunk!r}")
    metadata = hunk.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"hunk metadata must be a dict: {metadata!r}")

    def pick(*keys, default=None):
        for source in (hunk, metadata):
            for key in keys:
                if source.get(key) is not None:
                    return source[key]
        return default

    code = pick("code", "text", "hunk", default="")
    if not isinstance(code, str):
        raise ValueError(f"hunk code must be a string: {code!r}")
    message = pick("commit_message", "message", default="")
    symbols = pick("symbols", "symbol_names", default=[]) or []
    if isinstance(symbols, str):
        symbols = [symbols]
    return pick("id", "name"), code, message, [str(s) for s in symbols]


def _prepare(hunk, phrase_length):
    hunk_id, code, message, symbols = _hunk_parts(hunk)
    return {
        "id": hunk_id,
        "tokens": normalize_tokens(code),
        "symbols": sorted({s.lower() for s in symbols if s.strip()}),
        "phrases": message_phrases(message, phrase_length),
    }


def check_firewall(candidates, tasks, token_threshold=0.75,
                   symbol_threshold=0.5, phrase_threshold=0.5,
                   phrase_length=4, min_tokens=8):
    """Flag candidate/task pairs that look too alike.

    Returns one dict per flagged pair, in candidate then task order,
    with both indexes and ids, the three scores, the shared symbols
    and phrases behind the scores, and the list of reasons that met
    their threshold ("token_overlap", "shared_symbols",
    "shared_phrases"). Token overlap only counts when both hunks
    have at least min_tokens normalized tokens.
    """
    for name, value in (("token_threshold", token_threshold),
                        ("symbol_threshold", symbol_threshold),
                        ("phrase_threshold", phrase_threshold)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not 0 < value <= 1:
            raise ValueError(f"{name} must be in (0, 1]: {value!r}")
    if min_tokens < 0:
        raise ValueError(f"min_tokens must not be negative: {min_tokens!r}")
    prepared_candidates = [_prepare(h, phrase_length) for h in candidates]
    prepared_tasks = [_prepare(h, phrase_length) for h in tasks]

    flags = []
    for c_index, candidate in enumerate(prepared_candidates):
        for t_index, task in enumerate(prepared_tasks):
            if min(len(candidate["tokens"]), len(task["tokens"])) >= min_tokens:
                token_score = containment(candidate["tokens"], task["tokens"])
            else:
                token_score = 0.0
            symbol_score = containment(candidate["symbols"], task["symbols"])
            phrase_score = containment(candidate["phrases"], task["phrases"])
            reasons = []
            if token_score >= token_threshold:
                reasons.append("token_overlap")
            if symbol_score >= symbol_threshold:
                reasons.append("shared_symbols")
            if phrase_score >= phrase_threshold:
                reasons.append("shared_phrases")
            if not reasons:
                continue
            flags.append({
                "candidate_index": c_index,
                "candidate_id": candidate["id"],
                "task_index": t_index,
                "task_id": task["id"],
                "reasons": reasons,
                "token_overlap": round(token_score, 4),
                "symbol_overlap": round(symbol_score, 4),
                "phrase_overlap": round(phrase_score, 4),
                "shared_symbols": sorted(
                    set(candidate["symbols"]) & set(task["symbols"])),
                "shared_phrases": sorted(
                    set(candidate["phrases"]) & set(task["phrases"])),
            })
    return flags
