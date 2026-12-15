# Contamination checklist: using a repo's own git history as a benchmark

Date accessed for all sources below: Dec 14, 2026.

## What I opened, and what I didn't

- OPENED: BenchChecker, "Assessing the Credibility of Bug-Fixing Benchmarks for LLMs" (arXiv:2610.19447), https://arxiv.org/html/2610.19447 . I read the abstract, introduction, method summary, overlap table, results tables, findings, and limitations. I didn't verify its code or rerun anything.
- OPENED: "A Time-Consistent Benchmark for Repository-Level Software Engineering Evaluation" (arXiv:2603.26137), https://arxiv.org/html/2603.26137 . I read the full HTML text as fetched. It's a methodology paper with a baseline-only study, not a contamination measurement, and it says so itself.
- NOT OPENED: "Git History Is a Pangenome" (the third Question 3 item in NEXT_LEADS.md). NEXT_LEADS.md itself only opened a summary of it. The two places below that lean on it are labeled "per NEXT_LEADS.md" and shouldn't be quoted as checked against the paper.
- Items marked "our addition" aren't from either paper. They're standard runtime hygiene for our setup, included because the papers cover the training side and the prompt side, not what an agent can fetch inside the run. Treat them as unverified design choices, not findings.

## Why this matters, in numbers

- BenchChecker found that across 6 bug-fixing benchmarks (128 to 1,839 samples each, 9 to 171 source repos each), 85.2-100% of each benchmark's source repos were present in The Stack v2, and 62.4-78.9% of each benchmark's patches were present in The Stack v2. The denominator for each percentage is that benchmark's own repos or patches, not the pooled total.
- Filtering samples BenchChecker flagged as contaminated cut resolution rates by more than 20% relative to the original rate for the top-10 leaderboard submissions on medium-difficulty subsets of SWE-bench Verified and Multi-SWE-bench. The denominator there is each submission's own original resolution rate on that subset. I didn't find the subset sample counts in the parts I opened, so I'm not stating them.
- The time-consistent paper found prompt detail alone moved file-level F1 on React from 0.1898-0.2335 under minimal prompts to 0.6283-0.8078 under guided prompts, across its 3 models, with 90 historical PR tasks per model-prompt condition on React. It doesn't state a task count for DragonFly in the text I opened, so I'm not attaching one to the DragonFly figures.

## The checklist

### A. Pick the time boundary first, then build tasks inside it

- [ ] Fix a snapshot time T0 and a task window after it, and write both down before selecting any task. Why: the time-consistent design only works if there's a hard line between what the system may know (repo state at T0) and where tasks come from (PRs merged after T0). How to verify: the recorded T0 and window predate task selection in your notes or commit history, and every task's source PR merged inside the window.
- [ ] Record each model's training cutoff (frontier planner and local model separately), and flag any task whose fix merged before either cutoff. Why: BenchChecker's core observation is that training sets collect recent repo snapshots, so a patch merged before the cutoff and never removed is likely sitting in a training snapshot even if you assembled the task later. How to verify: per task, compare fix merge date against both cutoffs; if a cutoff isn't disclosed, record "cutoff not disclosed" rather than guessing, and treat the task as unverified on this axis.
- [ ] Prefer tasks whose fixes merged after both cutoffs, or whose repo was never public. Why: that's the only configuration where training-side contamination is ruled out by construction rather than argued away. How to verify: merge dates and repo visibility recorded per task. If our sealed set can't meet this for every task, that's fine, but the exceptions get labeled, not averaged away.

### B. Check patch persistence, not just patch existence

- [ ] For each task, check whether the fix (or an equivalent implementation) is present in the latest repo snapshot before each model's cutoff, not just whether the fixing commit exists. Why: BenchChecker's patch presence test works this way, because persistence into a recent snapshot is what puts a patch in training data. How to verify: check out the cutoff snapshot, look for the patched code blocks (exact, then similarity, then "does this version pass the task's tests"), and record present, absent, or inconclusive per task.
- [ ] Also check whether the patch appeared in any earlier public version, even if it's gone by the cutoff snapshot. Why: BenchChecker lists this as a limitation of its own method, since a patch removed or refactored before the cutoff snapshot can still have been in an earlier training snapshot, and per NEXT_LEADS.md a merged fix survives in a median of 18 later versions of the files it changed (denominator: the sample behind that summary, which I haven't opened, so treat the number as unverified). How to verify: search the fix's distinctive lines across history (`git log -S` or equivalent) and record first and last appearance.
- [ ] If the repo itself was plausibly in training, say so per task instead of asserting the set is clean. Why: BenchChecker's first stage is a repo presence test, and its conservative advice for history-trained models is to exclude samples from repos detected as present. How to verify: record public or private, popularity signals you actually checked, and whether you ran any presence probe. If you didn't probe, write "not probed."

### C. Stop the prompt from leaking the answer

- [ ] Build task prompts only from information available before the fix: the issue as filed, not the fixing PR's description, diff, review comments, or test outcomes. Why: the time-consistent paper names post-T0 PR descriptions, diffs, review comments, new files, and downstream test outcomes as outside the admissible boundary, and BenchChecker found about a third of its inspected resolved samples (21 of 61) had issue text that directly suggested the solution. How to verify: keep the source text for each prompt next to the prompt, and diff what you included against what the fixer knew.
- [ ] Scan each prompt for solution hints: named functions to change, exact error types to raise, stack traces that pinpoint the line, linked commits. Why: hints lower difficulty in a way that looks like model skill, and they won't be there in real use at the same rate. How to verify: a second pass over prompts with a hint checklist, recorded per task as hint present or absent. If you keep a hint because it's realistic, keep it in both arms and label it.
- [ ] Fix one prompt granularity for the whole run and report the exact template. Why: prompt detail moved F1 by roughly 0.4-0.57 points in the time-consistent baseline (denominator: 90 React tasks per model-prompt condition, 3 models), so an unreported prompt change can swamp the effect we're measuring, which is token cost per accepted change. How to verify: the template is versioned, every task uses it, and any exception is logged with a reason.
- [ ] Don't let the frontier planner see more task information than the local model gets in the comparison arm, unless that's the variable under test. Why: matched conditions are what make the cost comparison mean anything. How to verify: log the exact prompt each model received per task, including planner instructions.

### D. Tests are part of the benchmark, so treat them as leak surface

- [ ] Keep fail-to-pass tests out of the agent's checkout, or record that they're in it. Why: a test added by the fixing PR often encodes the expected behavior precisely enough to reconstruct the fix, which is leakage through the environment rather than the prompt. How to verify: list test files present in the run checkout versus test files added by the fix; the overlap should be empty or labeled. (Our addition: neither paper tests this directly, though BenchChecker's patch test uses the sample's test suite as an equivalence check, which shows how much information tests carry.)
- [ ] Check that the tests you score with actually fail on the pre-fix snapshot and pass on the fix. Why: if they pass before the fix, the task is broken and any "accepted change" is meaningless; if they fail after the fix, you're scoring environment drift. How to verify: run the scoring tests on both snapshots before any model run and record both results per task.
- [ ] Reject degenerate accepted patches: empty diffs, test-only edits, hardcoded expected outputs, deleted failing tests. Why: token cost per accepted change is our primary measure, so a cheap degenerate patch that passes scoring corrupts the headline number directly. How to verify: inspect every accepted diff, or at minimum every accepted diff under a size threshold, and record the inspection. (Our addition.)

### E. Seal the set, and dedup against what's already public

- [ ] Keep tasks, fixes, and scoring tests out of any public repo, issue tracker, or post until the run is done and reported. Why: once a fix is public, it's candidate training data for the next model version and the task can't be reused cleanly. How to verify: the sealed set lives in a private location with a recorded hash, and nothing from it has been pushed publicly.
- [ ] Check each task against public benchmarks (SWE-bench and kin) for the same repo, issue, or fix. Why: a task that duplicates a public benchmark item inherits that benchmark's contamination, which BenchChecker measured at 62.4-78.9% of patches present in The Stack v2 across its 6 benchmarks (denominators: each benchmark's own patch count, 128 to 1,839). How to verify: search public benchmark instance lists for the repo and issue number, and record checked or not checked per task. If you can't check exhaustively, say which lists you checked.
- [ ] Dedup within our own set: no two tasks whose fixes touch the same lines or whose prompts give away each other's answers. Why: with a small sealed set, one duplicated easy task moves the rate a lot. How to verify: pairwise check of changed files and prompt text before freezing the set. (Our addition, though it follows from the small denominator.)
- [ ] Freeze the set before the first scored run, and treat any later change as a new version. Why: swapping tasks after seeing results is selection, even when it's well intentioned. How to verify: hash and date recorded at freeze; changes after that get a version bump and a written reason.

### F. Runtime hygiene inside the run (our addition, unverified by the papers)

- [ ] Give the agent a checkout with no future history: no remotes, no branches or tags past T0, no reflog, no stash, no packed refs pointing forward. Why: `git log --all` or a stray remote branch hands the agent the fix directly, and neither paper covers this because they study training and prompt leakage, not the container. How to verify: in the run environment, list refs and remotes and confirm nothing resolves past T0; try the obvious retrieval commands yourself before the run.
- [ ] Decide network access explicitly and record it. Why: a public repo's fix is one fetch away if the agent has network and knows the repo. How to verify: network off, or allowlist recorded, and the setting is the same in both arms.
- [ ] Log every tool call that touches git history or the network. Why: if a result looks too good, the log is how you tell skill from retrieval. How to verify: logs exist per task and you've eyeballed at least the accepted ones.

### G. What to record per task

One row per task, filled in before the run where possible:

- [ ] Repo, visibility (public or private), and snapshot commit at T0.
- [ ] Source issue and fixing PR or commit, with merge date.
- [ ] Each model's training cutoff, or "not disclosed," and whether the fix merged before or after it.
- [ ] Patch persistence result: present, absent, or inconclusive in the cutoff snapshot, and first or last appearance in history if checked.
- [ ] Repo presence: probed or not probed, and the result if probed.
- [ ] Prompt source text, template version, and hint scan result.
- [ ] Scoring tests: fail-to-pass and pass-to-pass lists, results on pre-fix and post-fix snapshots, and whether any scoring test was visible in the agent checkout.
- [ ] Public benchmark overlap check: which lists checked, result.
- [ ] Runtime settings: refs and remotes stripped (yes or no), network setting, harness and version.
- [ ] Outcome: accepted or not, diff inspected or not, frontier tokens, local tokens, and cost with the local model priced in.

## How to report it

- [ ] Report contamination status per task, not as a blanket claim about the set. A task that fails a check isn't automatically dropped, but it gets labeled and, if there's enough tasks, results get reported with and without it. With a small set there may not be enough tasks for that split, in which case say so plainly instead of implying robustness you don't have.
- [ ] State which checks you didn't run. "Not probed," "cutoff not disclosed," and "overlap not checked" are honest labels; silence reads as clean.
- [ ] Don't borrow BenchChecker's percentages as our contamination rate. Their denominators are 6 public benchmarks built from popular repos; our sealed set is a different population, and the number we'd report is the count of our own tasks flagged out of our own task total.
