# How this experiment is actually run

Written Dec 14, 2026 from what was done, not from a plan. Update it when the process changes.

## Roles
- **Frontier model (Claude):** plans, reviews, scores, writes state. Does not build what a free lane can build.
- **Free-GPU lanes:** Kaggle 2xT4 and Colab T4 run a local Qwen model behind llama.cpp with mini-swe-agent as the harness.
- **Laptop:** runs the hidden-test vault, the 9B local control, and all scoring.
- **Muse (free chat model):** research and small tools, fed through shared Drive docs. Treated as an untrusted contractor.
- **The owner:** approves anything outward-facing, points Muse at docs, signs in where needed.

## The loop
1. `STATE.md` is the single source of truth. Read it first, append to it after every step.
2. **Free-lane batch:** push a private Kaggle kernel (or run the Colab notebook), which builds or downloads llama.cpp, downloads the model, runs each task through mini-swe-agent, and writes a receipt plus one patch per task. Download the output.
3. **Score on the laptop:** `score_patch.sh TASK PATCH` makes a clean worktree at the task's parent commit, applies the patch, runs the hidden vault, prints pass or fail. The lane never sees the tests. Results are called "vault pass", never "accepted".
4. **Diagnose before any verdict:** read the real error, name one hypothesis, change ONE thing, rerun. At least 3 diagnosed attempts before a lane counts as blocked. Blocked means shelved with a reopen condition. Any quality compromise is logged as a labeled deviation.
5. **Record:** STATE.md, a sanitized note on GitHub, a raw note in Drive.

## The Muse queue loop
1. Write a numbered job list as a Drive doc (each job: file name, what it must contain, what to mark NOT OPENED or UNVERIFIED).
2. The owner points Muse at the doc. Muse writes files into the Drive root and logs them in `MUSE_LOG.md`, writing "QUEUE N DONE" at the top when finished.
3. Search Drive for files newer than the last doc; download exact bytes (the connector saves them to disk).
4. **Quarantine:** copy into `muse-roundN-quarantine/`, run its tests (code runs only after a read for network or subprocess use), check for personal details and ids.
5. Spot-check claims against primary sources. Example: Muse's prebuilt-binary note relied on secondary sites; the GitHub API confirmed the real asset names. Treat its sources as leads, its NOT OPENED markers as honest.
6. Merge into `bin/`, sanitize for the public repo, push, then post the next queue.

## Two copies of everything
- **Drive = raw.** May include task ids and private context. New docs only (the connector can't edit files it didn't make); numbered `NN title.md`.
- **GitHub = sanitized.** No personal details (the owner, not a name), no secrets, no hidden-test contents, no task ids or commit ids, no session links. Commits end with the Claude co-author line. Never merge via `gh pr merge`.

## Gates and rules that earned their place
- Hidden vault tests decide pass or fail. The gate itself is checked with degenerate patches (empty, stubbed bodies, special-cased input): empty and stub both fail on the 2 tasks tried.
- The preregistered files `PREREG.md` and `PREREG_AMENDMENT_1.md` are frozen. Anything new is a draft or an amendment.
- Sealed tasks (14 of 20) aren't opened before the screening stage ends.
- Fourteen sealed tasks can show "tokens halved, pass rate not clearly worse" but can't prove a pass-rate difference; "can't tell" is a valid result.
- No paid spend, no private code or data off the laptop, no deleting models, no deploys.
- Security tools that run agents with no sandbox are never installed on the host or given credentials; if tried, only in a disposable container with no secrets.

## Gotchas learned (so nobody pays for them twice)
- A compile on a 2-core Colab runtime ran past my own 3000 s timeout; a prebuilt llama.cpp tarball may avoid compiling at all (testing in Kaggle v3).
- Two tasks overflowed a 65,536-token window; mini-swe-agent's default step limit is 0 so it never stops itself, and its command timeout defaults to 30 s.
- Four of 6 first-batch patches were empty: no trajectories were saved, so the cause is unconfirmed. Later kernels save trajectories and diff against the base commit.
- Free-tier Colab has terms against some remote-access patterns; those lift only with a paid plan and a positive compute balance.
- Stop hooks that block ending a turn can cause repeated chatter that burns subscription turns; wait inside one polling command or one long wakeup instead.
