"""G1b-v2 gate = the G1b return-mode gate plus ONE change: the comment gate (Muse COMMENT_GATE_Q65).

Evidence: in run 1 (Kaggle la-g1b-v1, Dec 16) one task answered a NO_PATCH rejection by adding
comment lines only, and v1 counted that as a patch. v2 counts a changed file only if its diff has
at least one real content line for its file type:
- blank/whitespace-only lines never count (git -w / --ignore-blank-lines), EXCEPT indentation in
  .py/.yaml/.yml, where indent is syntax and counts;
- comment-only lines don't count: // and /* */ (block state tracked) for js/jsx/ts/tsx/mjs/cjs;
  # for py/sh/bash/zsh/yaml/yml/toml/rb/pl; # and ; for ini. A shebang (#!) is content;
- files with no comment syntax (json, md, txt, lockfiles, ...) count every non-blank line;
- code with a trailing comment counts; deletions of code, binaries, renames, mode changes count;
  deleting only comments does not; when in doubt a line counts as real.
Docstrings are NOT gated (deferred until docstring junk shows up).
Everything else (test-path skip, allowed list, rejection text, cap 2, outcomes) is v1's.
g1b_gate.py and g1b_gate_return.py are untouched."""
import os
import g1b_gate
from g1b_gate import _git, TEST_RE
from g1b_gate_return import G1bEnvReturn

SLASH = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
HASH = {".py", ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml", ".rb", ".pl"}
SEMI = {".ini"}
INDENT = {".py", ".yaml", ".yml"}

def _ext(p): return os.path.splitext(p)[1].lower()

def content_flags(path, lines):
    """One bool per line: is it real content for this file type?"""
    ext, in_block, out = _ext(path), False, []
    for raw in lines:
        s = raw.strip()
        if not s: out.append(False); continue
        if ext in SLASH:
            if in_block:
                if "*/" in s: in_block = False; out.append(bool(s.split("*/", 1)[1].strip()))
                else: out.append(False)
            elif s.startswith("//"): out.append(False)
            elif s.startswith("/*"):
                rest = s[2:]
                if "*/" in rest: out.append(bool(rest.split("*/", 1)[1].strip()))
                else: in_block = True; out.append(False)
            else: out.append(True)
        elif ext in HASH: out.append(not (s.startswith("#") and not s.startswith("#!")))
        elif ext in SEMI: out.append(not s.startswith(("#", ";")))
        else: out.append(True)
    return out

def _diff_has_content(path, diff):
    if any(t in diff for t in ("Binary files", "rename from", "old mode")): return True
    plus = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    minus = [l[1:] for l in diff.splitlines() if l.startswith("-") and not l.startswith("---")]
    if not plus and not minus: return bool(diff.strip())
    return any(content_flags(path, plus)) or any(content_flags(path, minus))

def meaningful_changes_v2(cwd, allowed=None, base="HEAD"):
    """Return (counted_paths, outside_paths, comment_only_paths)."""
    changed, skipped = set(), []
    flags = {}
    for line in _git(cwd, f"git diff {base} --numstat").splitlines():
        a, d, p = line.split("\t", 2)
        if a == "-": flags[p] = True; continue
        ws = "" if _ext(p) in INDENT else "-w "
        diff = _git(cwd, f"git diff {base} {ws}--ignore-blank-lines -U0 -- '{p}'")
        if diff.strip(): flags[p] = _diff_has_content(p, diff)
    for p in _git(cwd, "git ls-files --others --exclude-standard").split():
        try:
            with open(f"{cwd}/{p}", errors="ignore") as fh: txt = fh.read()
        except OSError: continue
        if txt.strip(): flags[p] = any(content_flags(p, txt.splitlines()))
    counted, outside = [], []
    for p in sorted(flags):
        if TEST_RE.search(p): continue
        if allowed and not any(p == a or p.startswith(a.rstrip("/") + "/") for a in allowed): outside.append(p); continue
        (counted if flags[p] else skipped).append(p)
    return counted, outside, skipped

class G1bEnvReturnV2(G1bEnvReturn):
    """Return-mode gate with the v2 counter. Logs COMMENT_ONLY when a submit's only changes were comment/format."""
    def _check_finished(self, output):
        if not hasattr(self, "comment_only"): self.comment_only = []
        seen = []
        def counter(c, a=None, b="HEAD"):
            counted, outside, skipped = meaningful_changes_v2(c, a, b); seen.append(skipped)
            return counted, outside
        orig = g1b_gate.meaningful_changes
        g1b_gate.meaningful_changes = counter
        try:
            return super()._check_finished(output)
        finally:
            g1b_gate.meaningful_changes = orig
            if seen and seen[-1]:
                self.comment_only.append(seen[-1]); self.log.append("COMMENT_ONLY")

    def execute(self, action, *a, **k):
        out = super().execute(action, *a, **k)
        ex = out.get("extra") if isinstance(out, dict) else None
        if isinstance(ex, dict) and "g1b_rejection" in ex:
            ex["g1b_comment_only"] = self.comment_only[-1] if getattr(self, "comment_only", None) and "COMMENT_ONLY" in self.log[-1:] else []
        return out
