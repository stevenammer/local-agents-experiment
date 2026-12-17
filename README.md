# Can a cheap model do the work so the expensive one only has to think?

New here? The [field guide](FIELD_GUIDE.md) tells the story in plain English: what I built, what broke, and where to check me.

I build with AI agents, and I was burning through my subscriptions fast. So I'm testing whether local and free models can take over the implementation while the big ones plan and review. This is the running log, wins and losses both.

## Where things stand (Dec 17, 2026)

- Experimenting is paused here on purpose. The last jobs for both free assistants (Muse 79, Dots 06) are done, and nothing more is queued.
- Newest coding result: the Qwen4-35B model passed the same 3 of 6 hidden-test tasks in all three runs. That meets the three-runs rule I set before starting. It doesn't prove it beats the older model. [Three runs, same result](QWEN4_THREE_RUNS_DEC17.md)
- Blind test result: plain rules scored 2/10, 7/10 and 4/10 on realistic notes (see effort-bench/RESULTS_DEC17.md).
- Weekly free limits ran out, so the experiment waits for Monday's reset.
- Done by workers: Muse 78 (due-date fixes; plain-code summary didn't improve), Dots 05 and 06 (blind test sets), Muse 79 (model_io.py, ready for a small local model).
- Next after the reset: run a small local model through model_io.py on the blind sets and compare it with the rules.


## Review it all (start here)

If you only read three things:
1. `effort-bench/RESULTS_DEC17.md`: the newest result. Plain code vs. a blind test on everyday assistant jobs.
2. `G1B_RUNS_RESULTS.md`: the free-GPU 35B coding runs, run by run. The three-run Qwen4 summary is in `QWEN4_THREE_RUNS_DEC17.md`.
3. "Where things stand" just below: what's running and what's next.

Everything else is supporting notes and the small tools behind the numbers.

## What we know so far

- On the two screening tasks I tried with Sonnet alone, both passed the hidden tests. That's an early baseline, not a head-to-head comparison. [README](https://github.com/stevenammer/local-agents-experiment/blob/main/README.md)
- Qwen4-35B-A3B at 4-bit passed 3 of 6 hidden tests in each of three screening runs, on the same three tasks every time. The passes are the small single-file fixes. [Three runs, same result](QWEN4_THREE_RUNS_DEC17.md)
- The pinned control and the two submit-gate versions ended with 2, 2 and 1 unusable outcomes, respectively. The gate log records what came back, not whether it passed hidden tests. [Submit-gate results](https://github.com/stevenammer/local-agents-experiment/blob/main/G1B_RUNS_RESULTS.md)

## What we haven't tested yet

- Whether Qwen4 is better. Three runs show its score is stable, but six tasks can't show it beats the older model. That needs a wider task set.
- Whether the submit gate gets me more working fixes. A patch in hand isn't the same as a pass. [Submit-gate results](https://github.com/stevenammer/local-agents-experiment/blob/main/G1B_RUNS_RESULTS.md)
- Whether cheap workers cut my subscription tokens per accepted change by half and finish within two passes of Sonnet alone on the 14 sealed tasks. That count includes planning, retries and review. [Preregistration](https://github.com/stevenammer/local-agents-experiment/blob/main/PREREG.md) · [Token accounting](https://github.com/stevenammer/local-agents-experiment/blob/main/PREREG_AMENDMENT_1.md)

## The setup

- A frontier model plans and writes the spec, then stops.
- A script runs the build loop. No model sits there waiting.
- A local model (on a 4 core mini PC) or a free GPU model writes the code.
- Tests the builder never sees decide pass or fail.
- A fresh reviewer gets a small packet: the spec, the change, the test result.

The pass rules are written down before the runs: [PREREG.md](PREREG.md) (frozen), with one dated clarification in [PREREG_AMENDMENT_1.md](PREREG_AMENDMENT_1.md). Draft ideas for follow-on tracks (pooled compute, a small fine-tune, model surgery), kept apart from the main test and labeled exploratory: [PLAN_EXTENSIONS.md](PLAN_EXTENSIONS.md).

## What I've measured so far

| What | Before | After |
|---|---|---|
| Startup load for an everyday session | 52,422 tokens | 36,176 tokens |
| Startup load for a lean, scripted task | 52,422 tokens | 21,240 tokens |
| Main instructions file | 34 KB | 13 KB |

These are startup loads on a tiny test prompt. They aren't a measure of total savings, and I haven't measured whether the lean setup writes worse code.

**Context compression** ([Headroom](https://github.com/headroomlabs-ai/headroom), small test, one run per arm): on JSON shaped tool output the session used 34% fewer tokens. On a plain log it saved about nothing, because the text compressor needs a model I left switched off.

## Free GPU lane (Kaggle, first working run)

It took four diagnosed attempts to get a free Kaggle GPU kernel (2x T4, 15 GB each) to build llama.cpp and serve a 35B-parameter mixture-of-experts model (Qwen3.6-35B-A3B, 4-bit, 22 GB). Each failure got one change and a rerun:

| Attempt | What broke | The one change |
|---|---|---|
| 1 | CMake failed, and my log truncation hid the real error | Log the tail of the build output |
| 2 | `CUDA::cuda_driver` target missing | Guessed a stubs path (wrong for this image) |
| 3 | Same error, after about 4 hours in the queue | Find the real libcuda on the machine and pass it to CMake |
| 4 | Build, download, load and speed all passed. The agent step failed in 0.6 s: Kaggle had unpacked my tar into a folder | Copy the folder when there's no tar |

What the run measured: build 38 minutes, model download 1.7 minutes, load 1.8 minutes, then about 1,400 tokens/s reading the prompt and about 66 tokens/s writing. That is far faster than the 4-core laptop CPU lane.

Fifth attempt (fixing the folder bug): the model made a change in 3.1 minutes of agent time, and **the hidden test passed it**. That's the same task Claude's Sonnet passed alone earlier, so this is one task and one run, not a rate. The agent then crashed with a context-limit error (34,678 tokens against a 32,768 window), after the patch was already written. Both were addressed in later runs: the notebooks now serve a 65,536 token window, and the Colab notebook uses a pinned prebuilt llama.cpp release instead of the 38 minute build (see the batch sections below).

Queue time on the free tier was the slowest part: hours, not minutes.

## The part where my own test was wrong

My earlier score said my best local model solved 2 of 10 coding tasks. When I opened it up, only 12 of 70 runs had actually tested any code.

- 13 runs: the prompt was bigger than the model's context window.
- 10 runs: a model's files were missing, so it never started.
- 35 runs: the answer couldn't be read.

That wasn't a result. It was a broken ruler. So the rule now is "not yet" before "doesn't work": if one number moves and another doesn't, I find out why first.

## Not done

- Local coding results are thin (about an hour per try); more are still needed.
- Many Kaggle tasks have run since this section was written (see above), and every score is a screening result.
- The comparison against the big model working alone, which is the one that matters.
- 15 of the 20 public tasks come from one repo, so read any score with that in mind.

## What's here

`meter.py` adds up token use per session from Claude Code's own logs. `run-settings.json` is the lean setting I use for scripted runs. The task list stays unpublished until the final round is scored.

I write the specs and judge what comes back. AI agents write most of the code.

## Tools

`meter_v2.py` (with `ratios.json`) adds the cache-write split, a per-model breakdown and a cost-unit proxy to the token meter; it matches `meter.py` on real sessions. `report_by_repo.py` builds the per-repo, per-lane table. Tests: `python3 -m unittest test_meter_v2 test_report_by_repo`. `ratios.json` holds recalled figures (unverified). `ratios_checked.json` is a re-check against the public pricing pages and shows cache-read prices differ by model (0.05x on some, 0.1x on most), so a single ratio overstates some runs. I have not yet re-opened those pages myself. `task_ledger.py` (tests: `python3 -m unittest test_task_ledger`) tracks which tasks have been looked at, so sealed tasks stay sealed.

## Newer tools and notes

`meter_v3.py` is the meter with per-model cache-read prices (re-run on one real Sonnet session: same 32,557 tokens, cost units 14,543.9 to 13,168.95). Note: with the real `ratios_checked.json` beside it, one test (Haiku 5.5 tier name) fails; with the built-in table all 25 pass. `stats_tools.py` has exact paired tests and intervals; `firewall_check.py` flags near-duplicates between candidate training data and task fixes. Notes written with a free chat model and spot-checked: `POLICY_CHECK.md`, `LICENSES.md`, `LITERATURE_VERIFIED.md`, `TUNING_NOTES.md`, `RISKS_AND_UNKNOWNS.md`, and the draft `PREREG_EXTENSIONS_DRAFT.md` (not frozen). Not all sources were re-opened by me.

## Running log

Everything below is the build log, oldest status first, then each round of tools and notes in order. It's kept whole on purpose, wins and losses both. The sections above are the current picture.


**Status (December 15, 2026): early, screening numbers.** Sample sizes are tiny (6 tasks per run), so read these as a first look, not a result. The table below is the December 14 snapshot, and later runs are in the sections underneath it, with repeats labeled.

| Setup | Screening tasks tried | Passed hidden tests | Tokens per task (Sonnet only) |
|---|---|---|---|
| Claude Sonnet alone (arm A) | 2 of 6 | 2 of 2 | 32,557 and 45,552 (cache reads included) |
| Local Qwen3.5-9B on a 4 core CPU | 3 of 10 (older task set) | 1 of 3 | about 20 to 60 min a task, no subscription tokens |
| Free GPU (Kaggle, 35B model), early batches only | 6 each | 1 to 3 of 6 per batch; many more runs since, see below | no subscription tokens |

What went wrong along the way, none of it a model result: the first Claude run made no edits because headless mode denied the Edit tool (one permission setting fixed it), and the first two Kaggle builds failed on a missing CUDA stub library (fixed one change at a time).

The local model's short answers are real edit blocks that applied cleanly, so the scoring ruler works. One failure hit its thinking-token cap on both tries, which points at a budget problem, not proof the model can't do it.

**Update (December 15, 2026): the real finding is context overflow.** Free-GPU 35B model, six screening tasks, one change per run, vault passes out of 6:

| Run | Change | Vault passes |
|---|---|---|
| v5 | control | 2 |
| v8 | control, exact repeat | 1 |
| v9 | must-edit prompt block | 2 (empty submits 2 to 0) |
| v10 | repro-first prompt block | 3 (empty submits 0) |
| v11 | repro-first, exact repeat | 2 (did not replicate; read as wobble) |
| v12, v13, v17 | control with a bigger context window (98304, 131072, 131072 repeat) | 1, 2, 3 |

The control band is 1 to 2 of 6, so every prompt arm so far sits in the noise. What caps all of them is that 2 to 3 of 6 tasks fill the 65536-token window at 32 to 56 steps and end without submitting, in every Qwen3.6 prompt arm tried here (the Qwen4 runs at the same window did not overflow, see the last section). Big whole-file outputs are a large share of what fills it. The tested fixes are a bigger window, an observation size cap, and a read-less-of-each-file prompt block; results for all three are further down. Six tasks is screening, not evidence, and the phrase here is always "vault pass", never "accepted".

**Next experiment (not started, not frozen):** a longitudinal test on one public repo, three setups doing the same five sequential changes, to see whether keeping history and context helps or costs more. Measured on cache reads and writes, not raw tokens.

**Update (December 17, 2026): a submit gate, and a second free GPU lane.** Three more Kaggle runs tested a gate that refuses an empty submit. Empty submits dropped from 1 to 2 of 6 to 0 to 1 of 6, but that's two runs a side and passes aren't scored yet, so it's not a result. One task got worse: the control hands back a patch in 1.3 minutes, and the gated run thrashed for 126 turns and still submitted empty. Details: [G1B_RUNS_RESULTS.md](G1B_RUNS_RESULTS.md). The Colab lane (9B model) took six tries to reach the tasks, mostly because I kept losing my own fixes, and the 9B explores instead of following a one-line instruction. Both problems are now handled in code: [COLAB_9B_LOG.md](COLAB_9B_LOG.md).


- Dec 17: [Qwen4-35B three runs, same 3 of 6](QWEN4_THREE_RUNS_DEC17.md)

## Round 15 additions
`meter_v3.py` (tier-name fix), `degenerate_patches.py` (cheating-patch fixtures for testing the hidden-test gate), `winrule_table.py` (win-rule table), plus notes: `PREBUILT_BINARY.md`, `MINI_METER_HOWTO.md`, `FREEHAND_PAPER_EXTRACT.md`, `BUILD_AND_RUN_NOTES.md`, `REPORT_TEMPLATE.md`, `NEXT_LEADS.md`. Notes are from a free chat model with sources marked NOT OPENED or UNVERIFIED where it didn't read them; treat as leads, not facts.

## Process
See `PROCESS.md` for how the experiment is actually run.

## Round 16 additions
`CONTAMINATION_CHECKLIST.md`, `STEP_LIMIT_AND_TIMEOUT.md`, `CONTEXT_OVERFLOW_OPTIONS.md`, `HARNESS_EFFECTS_NOTES.md`, `local_splitter_tactics.md`, `ONE_PAGE_STATUS.md`, `test_vault_special_case.py` (needs `degenerate_patches.py`). Same caveat as before: written by a free chat model, items marked NOT OPENED or UNVERIFIED are leads.

## Round 17 additions
Tools (stdlib, with tests): `TRAJECTORY_ANALYZER.py`, `compare_runs.py`, `validate_receipt.py`, `patch_sanity.py`, `batch_summary.py`, `traj_tokens.py`. Notes: context budget table, Kaggle quota plan, llama.cpp server flags, model alternatives, Colab compute units, token accounting, prompt variants, retry/verify design, sampling sweep draft (not frozen), glossary, risk register, open decisions, ideas backlog, a mini-swe-agent config for the per-step meter arm (untested). Same caveat: written by a free chat model; NOT OPENED and UNVERIFIED marks are leads.

## Round 18 additions
`egress_check.py` (does the worker reach the network or fetch upstream code), `traj_diff.py`, `report_fill.py`, `power_table.py`, `planted_edit_check.py` (all with tests), plus notes on mini-swe-agent default templates, speculative decoding, prompt cache and slots, mounting a prebuilt binary as a Kaggle dataset, code-search tool options, an experiment calendar and more leads. Harness-number checks still rest on a mirror, not the primary paper body.

## Round 19 additions
Experiment-arm configs in `configs/` (F0 baseline, F1 meter, F2 thin, F3 select, T4k truncate; each differs from F0 by one change, all UNTESTED and not yet runnable standalone), `config_diff.py` (enforces one change per arm), `results_csv_builder.py`, `run_all_tests.sh` (sequential), shared fake trajectory `fixtures/`, a tools index, and notes on free compute, quant and window options, the Kaggle CLI and spec quality.

## Round 20 additions
`kaggle_poller.py`, `kernel_metadata_gen.py`, `obs_sizes.py`, `score_log_parser.py`, `batch_gate.py` (all with tests), a verified F1 meter config and a full local config (both untested), and notes: sealed-task protocol, arm comparison plan (draft), overclaim audit of our own docs, failure taxonomy, license check, 9B CPU tuning, sampling defaults, status v2.

## Round 21 additions
`empty_patch_guard.py`, `overflow_budget.py`, `ledger.py`, `quota_tracker.py`, `replicate_plan.py`, `trajectory_redactor.py` (all with tests, 118 pass), an F4 "must edit before submit" config (untested, one change from F0, diff proof included), and notes: toolcall rendering verified from source, no-tool-call handling, context overflow handling, why a prebuilt CUDA build shows no devices, Colab prebuilt plan, spec packet template, replicate variance, second overclaim audit, Kaggle v4 result.

## Round 23 additions

New tools (all with tests, 120 passing in this batch): `run_summary.py` (batch dir to one table), `batch_compare.py` (two summaries to per-task changes plus the detectable-difference line), `step_trace.py` (where a run crosses the window), `patch_stats.py`, `allowed_files_gate.py`, `exit_status_histogram.py`, `kaggle_budget_plan.py`, `pre_upload_check.py`. `empty_patch_guard.py` v2 now separates clean empty submits, overflow with and without a patch, and format-error ends. Checked on real trajectories from batches 2 to 5: it classified all of them correctly.

New one-change configs (UNTESTED against the harness): F6 format forgiving, F7 step budget, and an F4+F6 combination that must not be pooled with one-change arms.

Notes: format-error limit and litellm overflow mapping verified from source (version in the batch still unverified), Qwen tool-call format, 35B MoE server flags, sampling sweep plan, experiment menu, arm comparison plan v2, failure taxonomy v3, overclaim audit 3.

## Round 24 additions

New tools (all with tests, 172 passing in this batch, 817 across the repo): `patch_apply_check.py`, `submit_flow_probe.py`, `repeat_command_detector.py`, `observation_hog_report.py`, `batch_timeline.py`, `replicate_stats.py` (exact interval for pooled repeats), `run_summary_md.py`, `config_lint.py`, `exit_code_table.py`, `tool_index.py`. `batch_gate.py` and `trajectory_redactor.py` were hardened (more encodings, lookalikes, archives, built-in secret and task-id shapes); that is a deliberate behavior change, and one older test was updated to match.

Design notes: `SPEC_FED_ARM_DESIGN.md` (packet rules, token accounting, refutation conditions) and `NEXT_THREE_BATCHES.md` (must-edit, step budget, control replicate). All UNTESTED recommendations. Batch 9 is the must-edit arm ported onto the 35B control (`kaggle_batch9/canary.py`): one prompt block added to the stock config, nothing else changed. It runs now; a result note will follow either way.

## Round 25 additions
Matrix, variance, must-edit, first-edit, patch-overlap and digest tools with tests (282 tests in this round, 1054 across the repo). Two one-change prompt configs (F11 repro-first, F12 plan-then-edit; config_diff shows one differing key each, both untested on a run). F4 readout plan written before the v9 result came back, plus a review of the F4 insertion routine and a re-ranked arm list. Screening only: n=6 gives signals, not evidence.

## Round 26 additions
Readout script for the F4 plan, empty-patch cause split, stable-set report, receipt gate, and two more one-change configs (F13 two-step submit, F14 no-repeat command), each one differing key, untested on a run. 1120 tests across the repo. Known gap: real run receipts don't record model or window, so the receipt gate rejects them on those two fields until it reads the canary constants instead.

## Round 27 additions
Receipt gate v2, canary diff checker, receipt schema checker, repeat counter (1189 tests across the repo). Two known gaps found on real data: the receipt gate can't find the model and window lines in real canary scripts, and the repeat counter appears to count each command twice on real trajectories (27 commands reported as 54). Both are queued for fixes; don't rely on either until then.

## Round 29 additions
overflow_by_step.py (lengths only; 39 tests). Run on real trajectories: overflow at 36 to 52 steps, 125K to 165K observation characters before it.

## Round 30 additions
obs_size_trend.py (lengths only; 34 tests). Real data: every run has a ~12K-char biggest observation; overflow tasks average 2.6K to 4.1K chars per observation, finishing tasks 1.4K to 2.3K.

## Round 31 additions
obs_size_trend.py v2 (histogram, skips non-trajectory JSON; 46 tests). Real data: overflow tasks hold 5 to 7 observations of 10K+ characters, finishing tasks 1 to 2. (This corrects an earlier note that said overflow was not driven by large observations.)

## Round 32 additions
top_obs_commands.py (counts and first word only; 48 tests). Real data: the biggest observations are whole-file cat output, sometimes the same file twice.

## Round 33 additions
run_digest.py, run_compare.py, obs_cap_config.py, minutes_vs_cap.py, test_not_found_probe.py (68 tests, all synthetic fixtures; each also run on real batch output). run_digest prints one line per task (exit status, steps, overflow, observation sizes). run_compare gives the vault-pass table with exact intervals and sign tests; at 6 tasks every pairwise verdict is "can't tell".

## Repeat of the repro-first prompt block (screening, n=6)
Same prompt, same model, run twice: 3 of 6 then 2 of 6 vault passes (control runs: 2 of 6 and 1 of 6). Inside the noise band; no effect claimed. Exit statuses on the repeat: 3 context-window overflows, 1 new repeated-format error, 2 submits.

## Round 34 additions
reread_detector.py (counts and step numbers only, paths hashed and never printed; 75 tests). Real data: overflow tasks reread the same few files many times (13 to 18 reread events across 4 distinct files on one task, in three separate runs). A reread after an edit can be legitimate, so this is a measured pattern, not proof it causes the overflow.

## Round 35 additions
batch_report.py (one joined line per task: vault result, patch size, minutes, exit status, steps, overflow, mean observation size, reread events; counts only; 39 tests). It reads a batch-output directory and a scores CSV. One local fix: the preflight probe trajectory is not a task, so it no longer makes the self-check fail.

Also added in docs: pre-declared readout plans for the window arms and for the read-files-in-slices arm, written before those runs were read.

First window result (98304 vs 65536): 1 of 6 vault passes, overflow 2 of 6, one task ran into the 25 minute cap instead. Under the pre-declared plan that is "overflow moved, not fixed".

## Window result, second point (screening, n=6)
Window 131072 (control prompt, one change): overflow 0 of 6, all six tasks submitted, 2 of 6 vault passes (control band is 1 to 2 of 6), no task near the 25 minute cap. Window 98304 still overflowed on 2 of 6. So the window removes overflow, and what is left is a different shape: tasks that submit an empty patch after a long run. The model fit in memory at 131072 on the two free 15 GB GPUs (about 12.7 and 12.2 GB used after load).

Correction on the window result: the pre-declared plan counts a rise in empty submits (3 of 6 against a baseline of 2) as harm-shaped, so the 131072 run reads as "overflow removed, empty submits up", not as a neutral result. Under the plan's rules that means no repeat and no combining it with another change to rescue it.

## Read-files-in-slices prompt result (screening, n=6)
The prompt block that tells the agent not to cat whole files did not change its behavior: observations still hit 11.5K to 12.8K characters on 5 of 6 tasks and reread events were 63 (baseline 35 to 54). Overflow rose to 4 of 6 (control 2 of 6) with 2 of 6 vault passes. By the pre-declared plan that is the harmful row: no repeat and no rescue combination. A prompt asking a small model to read less was not followed; a mechanical limit (the observation cap arm, running now) is the next test.

## Observation cap, and the repeat of the 131072 window (screening, n=6)
The observation cap (v15) read as harm: 1 of 6 vault passes, overflow 4 of 6, 109 reread events, so it stops as a standalone fix. The pre-declared "harm second look" was an unchanged repeat of the 131072 window run (v17): 3 of 6 vault passes, no overflow, 2 empty submits (v13 had 3), 54.3 minutes against 78.6. Same config, same prompt, and the two runs differ by one pass, 24 minutes and 28 reread events, which is the noise floor for single runs on this setup. The window result therefore stands as "removes overflow, no measurable pass-rate change". An exploratory run with an extra prompt block (v16) scored 2 of 6 and is not evidence for anything. Nothing here is pooled across models, quantizations or hosts.

## A different model: Qwen4-35B-A3B, 4-bit (screening, n=6, two runs)
Same harness, same six tasks, same 65536 window as the first controls, but a different model family release and quantization (UD-IQ4_XS), so this is a new baseline and not comparable to the earlier runs. Result: 3 of 6 vault passes, overflow 0 of 6, no empty submits, 75 minutes. The earlier controls with the other model at this window had 2 to 3 overflow or empty runs. The pass count sits inside the earlier 1 to 3 band, so I'm reading it as "fit the window and submitted on all 12 task runs", not "better at coding". One run says nothing about run-to-run noise (the repeat of the 131072 run moved by one pass and 24 minutes). A repeat comes before any claim.

**Repeat (unchanged config, second run):** 3 of 6 vault passes again, on the same three tasks (the other three fail the vault on both runs), all six trajectories submitted, no overflow, no empty patches. Two runs, same score, same tasks: that repeats at n=6 screening. It is still a screening result on one model and quantization, it is not pooled with the earlier model, and it is not a claim that the model is better.

## Dec 17 afternoon: second free worker, and what it found

Dots joined as a second free worker next to Muse, picking up research and review jobs from the same Drive board (checks every 30 minutes). Its first three results, in short:

- **Oracle Always Free box (2 to 4 ARM cores):** published CPU benchmarks show no 7B to 32B model anywhere near interactive speed. An 8B model runs at roughly 2.5 to 6 tokens a second. So the free box is for running tests and scoring, not for hosting the always-on model. These are published numbers Dots collected, not our own runs.
- **Free coding APIs:** first picks to pilot are Cloudflare Workers AI (GLM-4.7-Flash, inside the free daily allowance only for short prompts) and Vercel's Qwen4-35B route (cheap, but not free). Groq's free tier caps at 100 requests a day, too tight for a full agent loop.
- **README outsider read:** the first table reads like a leaderboard, and "passed hidden tests" needs to be clearly separated from "submitted". A "What we know / What we haven't tested" section is coming.

Muse's queue 74 added `patch-cleaner/` (see its README). Both workers' free weekly limits are nearly spent, so queues are cut to work that leads to a scored result.


## License

MIT.

## More of my work

This is one of ten public projects. The [field guide to my profile](https://github.com/stevenammer/stevenammer/blob/main/FIELD_GUIDE.md) shows how they fit together.
