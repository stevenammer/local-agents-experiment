# Glossary (queue 5, job 13)

Coverage, honestly: I read docs 25, 26, and 27 in full, plus RISKS_AND_UNKNOWNS.md in full, and I skimmed the earlier outputs in night-queue/out, night-queue2/out, and night-queue3/out (headings and selected files, including REPORT_TEMPLATE.md, PREREG_EXTENSIONS_DRAFT.md, and ONE_PAGE_STATUS.md). Docs 01 to 24 aren't all available here and I didn't read them in original form for this job, so anything resting on them is secondhand through those outputs and is labeled that way. Terms I couldn't ground are flagged UNVERIFIED instead of defined from memory.

Plain language first. This file isn't a substitute for the frozen prereg, which I didn't read.

## The experiment in one breath

A frontier model plans and reviews, a free or cheap local model writes most of the code, and the question is whether that stretches a paid subscription allowance about twice as far without passing many fewer tasks. That's the setup as docs 26 and 27 and ONE_PAGE_STATUS.md describe it.

## Terms

**Accepted change.** A change that counts toward the headline metric. Secondhand from the skimmed outputs: in screening, a vault pass alone has been called accepted, which reviewers flagged as a naming collision. Doc 26 is explicit that scoring results are "vault pass", never "accepted". The exact frozen definition is UNVERIFIED here.

**Arm.** One way of doing the same tasks, compared against the others on the same task set. If arms don't do the same work, the comparison doesn't mean much.

**Arm A.** The frontier assistant working alone, the baseline. Secondhand from RISKS_AND_UNKNOWNS.md: it passed 2 of 2 screening tasks at about 39k tokens each, 85 to 87 percent of it cache reads.

**Arm K and arm L.** The local-worker arms, as named in RISKS_AND_UNKNOWNS.md and REPORT_TEMPLATE.md. The exact split between K and L is UNVERIFIED here because I didn't read the docs that define it, so I won't guess. What the outputs do show: K is the arm whose tokens per accepted change must come in at most half of arm A's, passing no more than 2 tasks fewer of 14, and extension drafts treat a Colab repeat of K as a replication, not a pool to merge into K.

**Batch.** One free-lane run over a set of tasks: one kernel or notebook session that builds or downloads the serving software, downloads the model, runs each task via mini-swe-agent, and writes a receipt plus one patch per task (doc 26).

**Cache reads.** Tokens re-read from saved context instead of processed fresh. They're the cheapest token type, and secondhand they dominate arm A's total, so halving total tokens may not halve what the owner feels.

**Can't tell.** A first-class result, not a failed win. It means the run as it actually happened doesn't separate the arms well enough to call it. Doc 26 says the sealed 14 can show tokens halved with pass rate not clearly worse, but not a pass-rate difference, so can't tell may be the honest answer.

**Canary.** A small early run whose job is to prove the lane works end to end before it's trusted with real tasks. If the canary crashes, that's instrument news, not model news.

**Config hash.** A fingerprint of everything that could change a result, so a run can be checked against the sealed record. REPORT_TEMPLATE.md asks whether every hash matches and treats a mismatch as a can't-tell trigger. Which fields the hash covers is UNVERIFIED here.

**Contamination.** The answer leaking into the test: a fix already in training data, a prompt that gives it away, or an agent fetching the upstream repo mid-run. One leak can poison every number after it.

**Context overflow.** The conversation outgrows the model's window mid-task. Doc 26 says 2 tasks overflowed a 65,536-token window. It isn't a wrong answer; it's the ruler snapping.

**Degenerate patch.** A patch that looks finished without doing the work: empty diff, stub bodies, hard-coded expected output, or deleted failing behavior. Doc 26 says empty and stub-body patches failed on the 2 tasks checked. The hard-coded cheat is still untried (doc 24).

**Discordant pair.** A task where one arm passes and the other fails. Pairs where both arms agree don't enter the sign test (REPORT_TEMPLATE.md). Totals can look tied while many discordant pairs hide underneath, which is why paired counts matter more than pass totals.

**Firewall.** The rules and checks keeping sealed answers, hidden tests, and task fixes out of anything a model trains or tunes on. The exact checks are UNVERIFIED here; I only saw the term in skimmed outputs.

**Free lane.** The borrowed-GPU route: Kaggle 2xT4 or Colab T4 running an open model behind llama.cpp, driven by mini-swe-agent (doc 26). Free doesn't mean costless; it queues, it compiles, and its quota can move.

**Frontier model.** The expensive top-tier assistant. Here it plans, writes specs, reviews, scores, and writes state (doc 26). Its tokens are the scarce resource being measured.

**GGUF.** The file format llama.cpp loads model weights from. A quantized GGUF is a compressed copy small enough to fit the hardware at hand.

**Harness.** Everything around the model that turns text into work: prompts, tools, limits, observation formatting, and the loop itself. Skimmed harness notes say harness choice can move pass rates, so it isn't neutral plumbing. Any specific number is UNVERIFIED here.

**Kernel.** A Kaggle notebook job. Here it's the unit that builds or downloads llama.cpp, fetches the model, runs tasks, and produces the receipt and patches.

**KV cache.** The model's working memory of the conversation so far, stored on the GPU. It grows with context length, so a bigger window eats VRAM that could have held model weights. Quantizing it trades a little quality for room (doc 27, job 6, lists the flags; the tradeoff size is UNVERIFIED here).

**Lane.** One execution route with its own hardware and rules, such as the Kaggle lane, the Colab lane, or the laptop lane. Results from different lanes aren't automatically poolable.

**McNemar test.** A paired test that only looks at discordant pairs and asks whether the split between them is lopsided enough to mean anything. With few discordant pairs, even a clean-looking split can be noise. Note: REPORT_TEMPLATE.md describes an exact sign test on discordant pairs, while PREREG_EXTENSIONS_DRAFT.md says exact McNemar. Which one the frozen prereg specifies is UNVERIFIED here, and the two aren't identical, so don't use the names interchangeably.

**Meter.** The running count logged per step or shown to the agent: calls used, cost so far, elapsed time. If the meter changes mid-experiment, token numbers stop being comparable unless they're recomputed under one version.

**Mini-swe-agent.** The small agent harness that drives the local model through shell commands. Doc 25 notes its defaults bite: environment.timeout 30 seconds, step_limit 0 meaning it never fires, and cost_limit inert on a local model.

**MoE offload.** A mixture-of-experts model only activates part of itself per token, so some expert weights can live in system RAM while the rest sits on the GPU. Doc 27, job 6, names the llama.cpp flag `--n-cpu-moe` for this. More offload fits bigger models and runs slower; how much slower here is UNVERIFIED.

**Observation.** What the agent sees back after a command: output, errors, and any meter line. Giant observations, like a whole file dumped at once, are a leading suspect in context overflow.

**Observation truncation.** Capping how much command output the agent gets to see. Doc 25 proposes diagnosing the 2 overflowed trajectories first, then testing 10,000 down to 4,000 chars. It's a treatment change, not a free fix, because the model sees less.

**Parent commit.** The exact starting state of a task, before the real fix. Patches get applied on a clean worktree at that commit and scored there (doc 26). Bundles carry parent trees only, never commit ids, so the agent can't look the fix up by id (secondhand).

**Patch.** The diff a run hands in. Empty patches are a live mystery: doc 26 says 4 of 6 first-batch patches were empty with no trajectories saved, cause unconfirmed.

**Preregistration, or prereg.** The plan and win rule written and frozen before the sealed run, so the bar can't move after results arrive. Doc 26 says PREREG.md and PREREG_AMENDMENT_1.md are frozen. The extensions draft isn't frozen and needs the owner's go (secondhand).

**Quarantine.** Where Muse's returned files sit until they're checked: tests run, personal details and ids looked for, claims spot-checked against primary sources, and only then merged (doc 26). Muse is treated as an untrusted contractor.

**Quantization.** Compressing model weights to fewer bits so the file fits smaller hardware. It saves memory and usually costs some quality. How much, on these tasks, is an empirical question, not a label on the file.

**Receipt.** The run's own record of what happened: steps, passes, patch sizes, minutes, build mode (doc 27, job 2, lists the fields). If it isn't in the receipt or the trajectory, it didn't happen for reporting purposes.

**Replicate.** A repeat run of the same config on the same tasks. Replicates measure variance: whether 2 of 6 was skill, luck, or weather. Secondhand rule from the extensions draft: the average is reported, never the best of repeats.

**Screening.** The 6 practice tasks used to tune and debug before the sealed run. Screening outcomes are vault passes, and tuning on them is allowed. Tuning on sealed tasks isn't.

**Sealed tasks.** The 14 final tasks, unopened until after screening (doc 26). They're scored once with the setup frozen, so nobody can tune to the final exam.

**Sealed-2.** A second hold-out set for extension work, as described secondhand in PREREG_EXTENSIONS_DRAFT.md. Its exact rules are UNVERIFIED here because that draft isn't frozen.

**Spec packet.** The frozen instructions the local worker gets: what to build, where, and how it'll be judged, without the hidden tests. Because a frontier model writes it, the spec is part of the treatment and its cost belongs on the books (risk 4).

**STATE.md.** The single source of truth for the experiment. Read first, appended after every step (doc 26). If it isn't in STATE, the next session doesn't know it happened.

**Step limit.** The cap on model calls in one run. Left at the default 0 it never fires and a looping agent eats the session. Doc 25 proposes an explicit 60 in a config that's still UNTESTED.

**Subscription tokens per accepted change.** The headline metric: all counted subscription tokens in an arm divided by that arm's accepted changes. It isn't a mean of per-task ratios, and if an arm accepts nothing it's undefined, not zero (REPORT_TEMPLATE.md). What counts in the numerator is exactly where gaming creeps in (doc 27, job 9).

**Trajectory.** The full saved record of a run: messages, commands, observations, costs, timestamps (doc 25, job 1, gives the format). It's how you diagnose overflow, empty patches, and network fetches after the fact. Runs without trajectories can't be diagnosed, only guessed at.

**Vault.** The hidden test set on the laptop that decides pass or fail. The model never sees it. Scoring applies the patch in a clean worktree at the task's parent commit and runs the vault there (doc 26).

**Vault pass.** The hidden tests pass on that clean copy. It isn't the same as a correct change, and it isn't "accepted" in the main run's sense. A patch can pass the vault and still game the test or break something outside it.

**Win rule.** The bar set before the run. Secondhand from REPORT_TEMPLATE.md: arm K wins only if it passes no fewer than arm A minus 2 of 14 and uses at most half of arm A's tokens per accepted change. Whether a discordant-pair minimum or a p-value threshold rides along is UNVERIFIED here, since I didn't read the frozen prereg.
