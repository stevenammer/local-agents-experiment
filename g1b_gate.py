"""G1b gate prototype (G1B_SPEC_Q48): empty = nothing left after dropping whitespace-only hunks and test-only files,
over staged + unstaged + untracked (ignored excluded), under allowed paths. Justified no-change path with history check.
Prototype only. Reads git, never mutates the index."""
import os, re, subprocess
from minisweagent.exceptions import InterruptAgentFlow, Submitted
from minisweagent.environments.local import LocalEnvironment

TEST_RE = re.compile(r"(^|/)(tests?/|test[_-][^/]*\.(py|[mc]?[jt]sx?)$|[^/]*_test\.py$|[^/]*\.test\.[mc]?[jt]sx?$)")

def _git(cwd, cmd):
    try: return subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True).stdout
    except OSError: return ""  # unreachable cwd: _repo_state reports it as GIT_ERROR

def meaningful_changes(cwd, allowed=None, base="HEAD"):
    """Return (counted_paths, outside_paths)."""
    changed = set()
    for line in _git(cwd, f"git diff {base} -w --ignore-blank-lines --numstat").splitlines():  # tracked, staged+unstaged, whitespace-only dropped
        a, d, p = line.split("\t", 2)
        if a == "-" or int(a) + int(d) > 0: changed.add(p)
    for p in _git(cwd, "git ls-files --others --exclude-standard").split():  # untracked with real (non-whitespace) content
        try:
            with open(f"{cwd}/{p}", errors="ignore") as fh:
                if fh.read().strip(): changed.add(p)
        except OSError: pass
    counted, outside = [], []
    for p in sorted(changed):
        if TEST_RE.search(p): continue
        if allowed and not any(p == a or p.startswith(a.rstrip("/") + "/") for a in allowed): outside.append(p); continue
        counted.append(p)
    return counted, outside

class G1bEnv(LocalEnvironment):
    def __init__(self, *a, max_rejections=2, allowed=None, **k):
        super().__init__(*a, **k)
        self.max_rejections, self.allowed = max_rejections, allowed
        self.rejections, self.log, self.history, self.outcome = 0, [], [], None
        self.workdir = self.config.cwd or os.getcwd()  # Kaggle config records cwd ""
        self.base = _git(self.workdir, "git rev-parse HEAD").strip() or "HEAD"  # base at start, so a mid-run commit still counts
    def reset(self):
        self.rejections, self.log, self.history, self.outcome = 0, [], [], None
        self.base = _git(self.workdir, "git rev-parse HEAD").strip() or "HEAD"
    def _repo_state(self):
        """Muse Q57 decision table. Returns (state, reason): OK, NO_REPO (true absence only) or GIT_ERROR (fail closed)."""
        try:
            r = subprocess.run("git rev-parse --is-inside-work-tree", shell=True, cwd=self.workdir, capture_output=True, text=True)
        except OSError:
            return "GIT_ERROR", "cwd_unreachable"  # cwd missing/unreadable: never absence
        if r.returncode == 127: return "GIT_ERROR", "spawn_failed"
        out = r.stdout.strip()
        if r.returncode == 0:
            if out == "true": return "OK", None
            return "GIT_ERROR", "bare_repo" if out == "false" else "unmatched_stdout"
        if os.environ.get("GIT_DIR") is not None or os.environ.get("GIT_WORK_TREE") is not None:
            return "GIT_ERROR", "stray_git_dir"
        first = (r.stderr.splitlines() or [""])[0]
        if r.returncode == 128 and first.startswith("fatal: not a git repository (or any"):
            return "NO_REPO", "not_a_repository"
        return "GIT_ERROR", "unmatched_stderr"
    def _is_repo(self):
        return self._repo_state()[0] == "OK"
    def _tag(self, e, outcome):
        self.outcome = outcome
        for m in (e.messages or []): m.setdefault("extra", {})["g1b_outcome"] = outcome
    def execute(self, action, *a, **k):
        self._tcid = action.get("tool_call_id")  # tool-calling models need the rejection as the tool reply
        out = super().execute(action, *a, **k)
        self.history.append((action.get("command", "").strip(), out.get("returncode")))
        return out
    def _claim_ok(self, submission):
        m = re.search(r"NO_CHANGE:\s*(.+)", submission)
        if not m: return False
        cmd = m.group(1).strip()
        return any(c == cmd and rc == 0 for c, rc in self.history)
    def _check_finished(self, output):
        try:
            super()._check_finished(output)
        except Submitted as e:
            state, reason = self._repo_state()
            if state != "OK":  # infra fault, never counted as model behavior, no rejection
                self._tag(e, state)
                for m in (e.messages or []): m.setdefault("extra", {})["g1b_repo_reason"] = reason
                raise
            counted, outside = meaningful_changes(self.workdir, self.allowed, self.base)
            if counted: self._tag(e, "PATCH"); raise
            sub = (e.messages[0].get("extra", {}).get("submission", "") if e.messages else "")
            if self._claim_ok(sub): self._tag(e, "NO_CHANGE_JUSTIFIED"); raise
            if self.rejections < self.max_rejections:
                self.rejections += 1; self.log.append("NO_PATCH")
                msg = {"role": "user", "content": "NO_PATCH: no meaningful change. Make the edit, or name a passing check.", "extra": {"reason": "NO_PATCH", "outside": outside, "g1b_rejection": self.rejections}}
                if getattr(self, "_tcid", None): msg.update(role="tool", tool_call_id=self._tcid)
                raise InterruptAgentFlow(msg)
            self._tag(e, "CLEAN_SUBMIT_EMPTY"); raise
