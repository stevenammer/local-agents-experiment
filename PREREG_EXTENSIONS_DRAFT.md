# PREREG_EXTENSIONS (DRAFT, not frozen)

Status: DRAFT only. It isn't approved, frozen, or run, and it doesn't touch the frozen main prereg or its sealed 14. Freeze needs the owner's go, a sha256 in STATE, and an adversarial review first. Source: PLAN_EXTENSIONS v1 summary (doc 18, Dec 14, 2026). The full local plan file wasn't in my inputs, so anything only in it is UNVERIFIED here.

Question: can a change in hardware, worker count, model, training, or model file keep vault pass rate close to the reference while cutting wall time, GPU time, or subscription tokens? Exploratory only; it can't prove equivalence at these sizes.

## Tracks and the one variable each changes

References, not tracks: A (Sonnet alone), K (Qwen3.6-35B-A3B on Kaggle 2xT4, mini-swe-agent, S8 config), L (Qwen3.5-9B on laptop). X3C scaffold is S8, not a track.

- K-REP-COLAB: same model file and harness as K, one Colab T4 with CPU expert offload (`--n-cpu-moe 26` in the plan). Variable: hardware and offload only.
- X1-POOL: more workers of the exact K config. Variable: worker count only. Throughput only, no quality claim.
- X1-CTRL-9B: Qwen3.5-9B on Kaggle with K's harness and flags. Variable: model only, under K's settings (Rule 11 limits the claim).
- X1-ORACLE: K's model on Oracle free CPU. Variable: hardware only. Gated on the owner's approval. Round 13 found the free shape can't hold the 22.1 GB file in RAM, so the file or shape must change first, logged as a deviation. Exact shape beyond that: UNVERIFIED.
- X1-SHARD: one model split across lanes with llama.cpp RPC. Variable: placement only. Shelved unless a model that doesn't fit one lane, allowed connections, and fast round trips all hold. RPC isn't run on an open network.
- X2-QLORA: 9B base plus a QLoRA adapter trained on firewalled public commit history. Variable: adapter only. Baseline is X1-CTRL-9B. Gated on the firewall, license check (UNVERIFIED), and a training smoke test; recipe and T4 fit aren't settled (UNVERIFIED).
- X3A-FIT1: pruned or lower-bit file of K's model that fits one T4. Variable: model file only for the quality comparison (Rule 10). Labeled deviation, speed option.
- X3B-MERGE: layer duplication. Parked; it doesn't run here. Reopen condition: a primary source showing an untrained self-merge giving a reproducible coding gain in this family (none found in round 13).

## Predictions, stated so they can fail

Each prediction names its falsifier. "Can't tell" is a reported outcome, not a pass.

1. K-REP-COLAB: pass or fail agrees with K on at least 5 of 6 dev tasks in each repeat. Falsified by 2 or more disagreements in either repeat.
2. X1-CTRL-9B: K averages at least 2 more vault passes of 6 than the 9B, hardware and harness fixed. Falsified if the averaged gap is 0 or reversed.
3. X2-QLORA: format failures plus reasoning-cap hits per run fall below the X1-CTRL-9B base, and averaged vault passes are no more than 1 of 6 below base. Falsified if either half fails. A pass gain is a bonus, not the claim.
4. X3A-FIT1 quality: averaged vault passes within 1 of 6 of the unpruned file under the same lane and offload. Falsified by a gap of 2 or more. Speed, reported apart: it fits one T4 with at least 32k context and decodes faster than Colab offload. Falsified if it doesn't load at 32k or isn't faster.
5. X1-POOL: wall time for a fixed batch falls as workers rise, with no outcome change beyond repeat noise. Falsified if it doesn't, or outcomes shift with worker count.
6. X1-ORACLE and X1-SHARD: no prediction until their gates clear and a hash exists. They don't run without a written prediction first.

## What counts as a pass

- Screening and dev outcome: a vault pass, meaning the hidden tests pass on a clean copy at the task's parent commit. It isn't "accepted" (Rule 12).
- A run that crashes, times out, hits the step cap, or returns unparseable output isn't a vault pass. It counts in the denominator.
- Infrastructure failures (queue, build, path, permission) aren't model results, but they're logged with the real error and counted as attempts. A rerun is a new logged run; it doesn't erase the failed attempt.
- Sealed-2 outcome: vault pass, scored once per family (Rule 6). If Opus review is added, its packet, prompt, and blindness get written here before freeze. Whether sealed-2 uses review: UNVERIFIED.

## Repeats and aggregation

- Every config runs each dev task exactly twice. If GPU time can't cover two repeats, the config isn't run that round.
- Aggregation is the average vault pass rate per run. Best of repeats is never reported as the result.
- Every repeat is reported, including crashes and timeouts. No repeat is added or stopped after seeing results.
- Comparisons are paired by task, with discordant pairs and exact McNemar where a p value is claimed. At 6 tasks, most gaps will read "can't tell."
- Per-repo rows appear in every table, with counts. Rows of 1 or 2 tasks are descriptive only.

## The 12 rules from EXTENSIONS_REVIEW

1. No extension model enters S8 for the current sealed 14. Any later entry can't be called arm K or L and must report its full search and training cost beside the token metric.
2. Training data drops any example that's a near duplicate of a task fix or test in code, message, or touched symbol, and duplicate patches across commit hashes get audited before training starts. An exact line filter alone doesn't clear data.
3. Extensions use a separate dev set, every screening look gets logged, and no extension-derived prompt or spec change reaches the main test unless it's counted as an S8 batch.
4. Colab runs stay a separate replication. They never pool into S8's noise band or freeze decision, which use Kaggle K runs only.
5. The meter version stays frozen across the main arms. Any change forces every arm's tokens to be recomputed under one version, and extension work uses separate sessions from main spec and review work.
6. There's one sealed-2 look per extension family in total. Any second look needs 14 fresh tasks plus a correction that counts every prior look and every headline metric, not just pass rate.
7. Sealed-2 is mined and sealed before extension screening starts, by a miner who hasn't seen the configs or their screening results.
8. Repeat count and aggregation are fixed before any run, passes are averaged per run rather than best of repeats, and every repeat is reported.
9. The config hash covers model file sha256, quant, llama.cpp build, server flags, context size, sampling settings, harness name and pinned version, prompt template, spec version, hardware, retry count, step cap, timeout, seed, and the adapter's training data and recipe hash where one exists.
10. X3A quality is compared with pruned and unpruned files under the same lane and offload settings, and the one T4 speed result is reported separately from quality.
11. The X1-CTRL-9B claim is limited to K's harness and flags on Kaggle, and a flag sensitivity run for the 9B is reported before any model size conclusion is drawn.
12. Screening outcomes are called vault passes everywhere and never share a table, denominator, or headline with main accepted changes.

## Firewall rules

- Per repo, the training cutoff is the earliest parent commit of any of the 20 public tasks. That commit and everything after it are dropped.
- Rule 2 applies on top of the cutoff: near duplicates in code, commit message, or touched symbol are dropped, and duplicate patches under different hashes are audited before training.
- Hidden tests never enter training data, prompts, or specs. Author names and emails are stripped, and commit ids aren't included.
- The task ledger puts each commit in at most one set. A commit in any eval set can't enter training.
- Later eval sets are mined after the training cutoff, and sealed-2 follows Rule 7's timing and blindness.
- Base models may have seen the public repos in pretraining. Qwen3.5 and Qwen3.6 training cutoffs are UNVERIFIED, so this stays a stated limit on every X2 result.
- No tunnel or port opening, no Oracle use, and no extension model in S8 without the owner's explicit go. Main path work gets GPU hours, Claude sessions, and the laptop first.

## Reported even if negative

Every config tried, including shelved and failed ones, with its hash. Every repeat, crash, timeout, format failure, and reasoning-cap hit. Failed predictions, labeled falsified. Tokens by type and meter version, wall time, GPU minutes, and the owner's minutes, kept apart, never added into one savings figure. Search and training cost for any trained, pruned, or merged model. Labeled deviations with their receipts. "Not yet (shelved)" with a reopen condition after 3 diagnosed attempts per blocker.

## Open before freeze

Dev set identity and size; sealed-2 miner and date; sealed-2 review; X2 license and smoke test; X1-ORACLE file or shape; GPU split; adversarial review. Each is UNVERIFIED until written down and checked.
