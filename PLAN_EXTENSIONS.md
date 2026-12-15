# PLAN EXTENSIONS v1 (Opus planner, 2026-12-14, DRAFT)

Status: proposal. Nothing here is approved, run, or frozen. It adds three ideas from the owner (one model across all compute, a little training, "brain surgery") without touching the main experiment.
Read first: STATE.md (truth), FULL_PLAN_v2.md, PREREG.md (FROZEN, sha256 8c967d40..., not edited), PREREG_LONGITUDINAL.md and its proposed resolutions.
Doc 17 (distributed compute research) was NOT found in `inputs/` or `a local downloads folder` when this was written. Every doc 17 idea below comes from the planner brief and is a lead only.
Two brief facts are newer than STATE and unconfirmed in STATE: the local 9B run at 4 of 10 (1 pass, 3 fail; STATE last logged 1 of 3), and the Colab batch running (STATE says not yet run).

## 0. What stays fixed (from the files)
- PREREG.md arms: A (Sonnet alone), K (Kaggle model, script driven), L (laptop model, script driven). Win: at least 50% fewer tokens per accepted change than A, pass rate no more than 2 of 14 below A, exact McNemar.
- FULL_PLAN S8 is the only place the main experiment tunes: one variable per batch (retry, harness, model, spec detail) on the 6 screening tasks, then one frozen config, scored once on the sealed 14 in S10.
- FULL_PLAN rule: a new config after S10 needs 14 newly mined sealed tasks.
- FULL_PLAN S13 already lists "a LoRA coder adapter trained on accepted public changes", only after S10 and preregistered, with an FP32 update canary first. Extension 2 below is that item; running it earlier is the owner's call (see section 9).
- Anti-pessimism rule (STATE): diagnosis before verdict, one change per retry, at least 3 diagnosed attempts per blocker, blocked means "shelved with a reopen condition", any quality compromise is a labeled deviation.

## 1. Registry of arms and tracks
One variable per row against the named baseline. "E" = new exploratory prereg, `PREREG_EXTENSIONS.md` (to be written, frozen before any sealed-2 run).

| Name | Varies (one thing) | Baseline | Prereg | Counts toward frozen win? |
|---|---|---|---|---|
| A | nothing (reference) | none | main, frozen | yes |
| K | nothing; Qwen3.6-35B-A3B UD-Q4_K_M, 2xT4, mini-swe-agent | A | main, frozen | yes (its S8-frozen config) |
| L | nothing; Qwen3.5-9B on laptop, lane_eval harness | A | main, frozen | yes (via S11 condition) |
| K-REP-COLAB | hardware and offload only (1xT4, `--n-cpu-moe 26`) | K | main, descriptive | no; replication and noise band only |
| X1-POOL | nothing; more workers of the K config | K | none (scheduling) | no; throughput only |
| X1-CTRL-9B | model only: Qwen3.5-9B on Kaggle, same harness and flags as K | K | E | no |
| X1-ORACLE | hardware only: K's model on Oracle free CPU | K | E | no |
| X1-SHARD | topology only: one model split across lanes (llama.cpp RPC or similar) | K | E | no |
| X2-QLORA | weights only: base plus adapter | X1-CTRL-9B (same base, lane, harness) | E | no |
| X3A-FIT1 | weights only: pruned or lower-bit file of K's model, all on one T4 | K-REP-COLAB | E, labeled deviation | no |
| X3B-MERGE | weights only: layer-duplicated merge | its source model | E, parked | no |
| X3C-SCAFFOLD | harness, prompt, retry, spec detail | K | main S8 (not new) | only through S8 |

Plain rule: no extension result counts toward the frozen win on the current sealed 14. Results are labeled EXPLORATORY everywhere (REPORT, Drive, public repo).
One exception path, needs the owner: S8 already allows "model" as a variable. If an extension model is ready before S8 freezes, the owner may let it enter S8 as a model candidate, screened like any other, with only the one frozen config going to S10.
Correction to the brief: scaffold and prompt tuning is not "no prereg impact". It is S8's job inside the main prereg. Running it as a separate track would tune on the same 6 tasks twice and change the K config mid-run. So X3C is S8, nothing new.

## 2. Shared method for every extension
- **Scoring:** same as K. Patch from the lane, applied on the laptop to a clean worktree at the task's parent commit, then `LA_TASK=<id> vault.py run la-public-v1 --target <tree>`. In screening, a vault pass alone is "accepted" (PREREG).
- **Config hash in every receipt:** model file sha256, quant, llama.cpp build, server flags, context size, sampling settings, harness name and pinned version, prompt template, spec version, hardware. Two runs are "the same config" only if all but hardware match.
- **Metrics per run:** vault pass, Claude tokens (four types, meter), GPU minutes, prefill and decode tok/s, VRAM and RAM peak, failure cause (format, steps or timeout, wrong location, wrong logic, environment, test defect, spec gap).
- **Screening is descriptive.** It ranks and kills; it never claims. Repeat each screening task twice per config where GPU time allows, so a 1-task difference is not read as signal.
- **Stop rule (all tracks):** 3 diagnosed attempts per blocker (setup, serving, harness, prompt). Then "not yet (shelved)" with a written reopen condition. "Doesn't work" needs a verified instrument, a verified knob, and 2 or more hypotheses tested.
- **Never delays main.** S7 to S10 get GPU hours, Claude sessions and the laptop first.

## 3. Extension 1: one model across all compute (X1)
**Position:** independent workers, each running a whole model, are the main route and are already running (K on Kaggle, K-REP-COLAB on Colab). Sharding one model over the internet adds network round trips per token. It is a low-priority lead behind a feasibility gate.

**X1-POOL and K-REP-COLAB (now, no new compute):**
- Hypothesis: the same model file and harness give the same pass pattern on Kaggle and Colab; only speed differs.
- Prediction: on the 6 screening tasks already running on both lanes, pass/fail agrees on at least 5 of 6. Falsified if 2 or more disagree.
- If it agrees: pool Colab runs as extra K repeats for S8's noise band, reported per lane. If not: diagnose (build, flags, offload numerics, sampling seed) before pooling anything.

**X1-CTRL-9B (answers "does the bigger model beat the 9B" cleanly):**
- Why: K vs L today differs in model, hardware and harness at once, so a gap can't be pinned on model size.
- Hypothesis: with hardware and harness fixed, the 35B-A3B passes more screening tasks than the 9B.
- Prediction: K passes at least 2 more of 6 than X1-CTRL-9B (the FULL_PLAN "2 or more tasks flip" threshold). Falsified if the gap is 0 or reversed across 2 repeats.
- Lane: Kaggle, one batch, after K's batch is scored. Budget: one batch run (STATE: about 0.75 GPU hours per good canary run, 38 min of it the build; cache the built binary first).
- Reopen if shelved: a harness or format fix that changes 9B parse rates.

**X1-ORACLE (needs the owner):** Oracle free CPU worker for the same model. Blocked on V3 (shape and RAM, unverified) and on approval to send public code there. If RAM can't hold the 22.1 GB file, a smaller quant is a labeled deviation, not a silent swap.

**X1-SHARD (exploratory, gated):**
- Gate 1: name a model that does not fit one lane (2xT4 holds K today) and has a written reason to beat K on screening. No target, no work.
- Gate 2: verify lanes may open the connections RPC needs (V1, V2) and that the RPC endpoint can be kept private (V6).
- Gate 3: measure round-trip time between lanes, compute an upper bound on decode speed from round trips per token, and compare it with the laptop lane's measured 0.8 tok/s write (STATE). Below that: shelve.
- Reopen: a co-located pair of lanes, or a target model whose screening gain justifies it.

## 4. Extension 2: train a bit (X2-QLORA)
- **Hypothesis:** a QLoRA adapter trained on firewalled public commit history of the same repos mostly improves format and edit style, not reasoning.
- **Prediction (falsifiable):** on the 6 screening tasks, 2 repeats each, format failures plus reasoning-cap hits fall below the base model's count, and pass rate is not more than 1 task below base. Falsified if format and cap failures don't fall. A pass-rate gain is a bonus, not predicted.
- **Base model (proposal):** Qwen3.5-9B, because a 9B in 4-bit may fit one T4 for QLoRA (unverified, V4) and it is the L model whose format miss and reasoning-cap hit are still undiagnosed. A 35B-A3B adapter waits on V4 and V5.
- **Baseline:** X1-CTRL-9B, same lane, harness and flags. The adapter is the only change. Train in the target harness's action format (mini-swe-agent), not lane_eval's, or the comparison is confounded.
- **Data and leakage firewall (script, counts only, no human sees which tasks are sealed):**
  1. Per repo, cutoff = the earliest parent commit of any of the 20 public tasks (screening and sealed), by first-parent order. Drop the cutoff commit and everything at or after it.
  2. Drop any training hunk that shares a line of 12+ characters with any task fix or test (the S3 spec script's rule).
  3. Hidden vault tests never enter the data. Strip author names and emails. No commit ids in the dataset.
  4. Any later eval set (sealed-2, longitudinal) must be mined after the cutoff, so it is automatically outside the data. If the adapter is retrained later, the cutoff moves to the earliest parent of every set it will be scored on.
  5. Known limit for all arms: the base models may have seen these public repos in pretraining. Can't be removed; report it.
- **Data size:** STATE counts oss-sss 282 commits, effort-demo 78, interview-coach 15 in total. Usable count after the firewall is unknown. If too few examples remain, record "not yet: too little data", reopen with other permissively licensed public commit data (lead, unverified).
- **Knob check (routing-surgery lesson in FULL_PLAN):** FP32 update canary first, adapter weights nonzero, training loss falls, held-out pre-cutoff commits scored before any screening run.
- **Lane and budget:** Colab or Kaggle leftover hours only, after main S8 needs. Proposed cap: one training run plus one screening batch per week until it earns more (the owner to set).
- **Scoring:** merged or served adapter runs the same 6 screening tasks; vault as in section 2.
- **Reopen if shelved:** a verified T4 recipe for this architecture, or more firewalled data.

## 5. Extension 3: "brain surgery" (X3)
**X3A-FIT1: fit K's model on one T4 without CPU offload**
- Hypothesis: an expert-pruned or lower-bit file of the same model runs fully on one 15 GB T4, much faster than Colab offload, with small quality loss.
- Prediction: fits in VRAM with room for at least 32k context, decode faster than K-REP-COLAB, pass rate within 1 of 6 of K-REP-COLAB. Falsified if it fits but loses 2 or more tasks.
- Note from STATE: even UD-Q3_K_M is 16.6 GB, above one T4, so this needs expert pruning or a smaller quant. Availability and quality claims of pruned files are unverified (V8).
- Deviation rule: if K-REP-COLAB works at full quality, X3A is a speed option, logged as a labeled deviation, never a silent replacement.
- Lane: Colab, after its current batch. First step is a load-and-speed test only, no agent run.

**X3B-MERGE: layer duplication (frankenmerge)**
- Parked at entry, not failed. Evidence is mixed and unverified (V9). Reopen: a verified, reproducible coding-benchmark gain for a self-merge in this model family, and memory room on a lane.

**X3C-SCAFFOLD:** handled in S8 (section 1). Free in money, not free in task reuse.

## 6. Ordering and lanes
Main path first: S7 (Claude, 3 sessions a day) then S8, S9, S10. Extensions use leftovers.

| Phase | Kaggle | Colab | Laptop (one resident model) | Oracle | Claude / Codex |
|---|---|---|---|---|---|
| 0 now | K batch (running) | K-REP-COLAB batch (running) | L 9B run owns it | none | write PREREG_EXTENSIONS draft; desk checks V1 to V12; X2 firewall script (counts only) |
| 1 after K batch scored | cache llama.cpp binary; X1-CTRL-9B batch | concordance check vs K | L continues | none | score patches on laptop |
| 2 | S8 batches first; X2 training only on leftover | X3A load test, then X2 if Kaggle is busy | adapter eval waits for L DONE; use residency `lane=` | X1-ORACLE if approved | hidden tests for each build by a separate writer |
| 3 | S10 | X3A batch | S11 if eligible | none | X1-SHARD desk gate only |
| 4 | sealed-2: at most 1 extension config | same | same | none | freeze PREREG_EXTENSIONS before mining sealed-2 |

- Kaggle and Colab are separate accounts' hardware, so they run in parallel. Kaggle concurrency and weekly quota are unverified (V1); the owner checks the quota page.
- Laptop: one resident local model, no parallel batch jobs. Any laptop extension job waits for the L run or takes its off hours, and the owner is told it will take a while.
- Codex lanes per STATE are out of quota until about Dec 19 to 20; Codex items start then.

## 7. Interaction hazards and controls
1. **Tuning on screening.** S8, X1, X2, X3 all reuse the same 6 tasks. Control: screening ranks only; every claim needs a hold-out. Optional dev set: STATE lists 60 shape candidates and 20 drops, so about 20 more may qualify (arithmetic, unchecked); a script can mine extension dev tasks from those, logged in a task ledger.
2. **Contamination.** X2 firewall in section 4. Plus a task ledger (`tasks/ledger.json`): every commit belongs to at most one set (screening, sealed, longitudinal, sealed-2, dev, training). The longitudinal sequence and sealed-2 are both mined after their freezes; the ledger stops them sharing commits.
3. **Multiple comparisons.** Many configs on 6 tasks means the best one looks good by chance. Policy: at most 1 extension config per round goes to sealed-2 (14 newly mined tasks, vault tests written by a separate agent first, scored once). If the owner wants 2, Bonferroni: each needs p below 0.025. Exact McNemar floor at 14 discordant pairs is 0.0001 (resolutions file), so that's reachable.
4. **Scaffold changes mid-run.** The K config is frozen per batch by its hash. Any harness, prompt, flag or spec change is a new config label, never mixed into an existing row. X3C lives in S8 only.
5. **Different models across lanes.** K vs L confounds model, hardware and harness. Report them side by side but attribute nothing to model size without X1-CTRL-9B. Lane results are pooled only after the concordance check, and always shown per lane.
6. **Resource sharing.** Extensions never take GPU hours, Claude sessions or the laptop from S7 to S10.
7. **Meter boundary.** Any meter change (C1) is logged in STATE before extension runs, so token numbers compare.

## 8. Verify before relying on it (all UNVERIFIED now)
- V1 Kaggle: rules on tunnels and inbound connections, concurrent GPU sessions, weekly GPU quota (the owner reads his quota page).
- V2 Colab Pro: rules on tunnels and long-running servers, compute unit use, session limits. Using units the owner already pays for is not new spend, but they are finite.
- V3 Oracle Always Free shape (CPU, RAM, disk) and what already runs there (memory says a local lane lives there).
- V4 QLoRA memory on a 15 GB T4 for a 9B and for a 35B-A3B MoE; T4 lacks bf16 (memory, unverified), which matters for the FP32 canary.
- V5 Training library support for Qwen3.5 and Qwen3.6 architectures, and converting a merged adapter to GGUF for llama.cpp.
- V6 llama.cpp RPC: per-token traffic, authentication, safe exposure.
- V7 Prima.cpp and any other doc 17 claim (doc 17 not found locally).
- V8 Expert pruning methods and published pruned or low-bit files for Qwen3.6-35B-A3B, with their quality numbers.
- V9 Frankenmerge evidence for coding tasks.
- V10 Licenses of the three public repos (and any third-party authors in history) allow training; commit metadata scrubbed.
- V11 Base model training cutoffs vs repo history (pretraining contamination; likely unresolvable, report as a limit).
- V12 Whether K-REP-COLAB offload changes outputs at all vs full-GPU K (concordance check covers it).

## 9. Next actions
| # | Action | Owner | Needs the owner's OK |
|---|---|---|---|
| 1 | Read K batch and Colab batch receipts; score on laptop; concordance check | Claude | no |
| 2 | Cache the built llama.cpp binary as a private Kaggle dataset | Claude | no (inside existing approval) |
| 3 | Write `PREREG_EXTENSIONS.md` from sections 1 to 7 (draft) | Claude | freeze: yes |
| 4 | Task ledger and X2 firewall script (counts only) | Codex terra (from about Dec 20); hidden tests by a separate writer first | no |
| 5 | Collect source links for V1 to V12 into a JSON with `verified:false` | Muse | no |
| 6 | Hand-check each V item from the primary source | Claude, the owner for quota pages | no |
| 7 | X1-CTRL-9B batch on Kaggle | Claude | yes: GPU hours split |
| 8 | X3A load test on Colab | Claude | yes: compute units |
| 9 | X2 training before S10 (moves S13 earlier) | Claude after V4, V5 | yes |
| 10 | X1-ORACLE (public code to Oracle) | Claude | yes |
| 11 | Any extension model as an S8 candidate | the owner decides | yes |
| 12 | Adversarial review of PREREG_EXTENSIONS before freeze | Codex luna | no |

Needs the owner, in one list: GPU and compute-unit split between main and extensions; X2 timing vs S13; Oracle use; whether an extension model may enter S8; freezing PREREG_EXTENSIONS; any tunnel or port opening.

## 10. One-minute summary
1. Main experiment and its frozen prereg are untouched. No extension counts toward the frozen win on the sealed 14.
2. Extensions get their own exploratory prereg (PREREG_EXTENSIONS, to write) and a new 14-task hold-out, mined after it freezes.
3. Idea 1: keep independent whole-model workers (already running). First check Kaggle and Colab agree on the same 6 tasks.
4. Add one clean control: the 9B on Kaggle with K's harness, so "bigger beats 9B" isn't confounded by hardware and harness.
5. Sharding stays a gated lead: no target model, no allowed connections, or too-slow round trips means shelved with a reopen condition.
6. Idea 2: QLoRA a 9B on a T4 with a strict firewall: nothing at or after any task's parent commit, no shared lines with any fix.
7. Prediction for training: fewer format and reasoning-cap failures, pass rate not worse by more than 1 of 6. Unverified until run.
8. Idea 3: fitting the big model on one T4 by pruning is a speed option logged as a deviation; frankenmerge is parked; prompt and scaffold tuning belong to S8.
9. Every run uses the same vault, a config hash, 3 diagnosed attempts per blocker, and at most 1 extension config per round to the hold-out.
10. Your calls: GPU split, training before S10, Oracle, extension model in S8, prereg freeze, any tunnels.
