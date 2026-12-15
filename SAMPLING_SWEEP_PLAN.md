# Sampling sweep plan (queue 10, job 21)

A small plan to compare the official thinking and non-thinking
sampling sets on the 6 screening tasks, as replicates. The values
come from `~/workspace/night-queue8/out/QWEN_SAMPLING_DEFAULTS.md`,
which copied them from the official Qwen3.6-35B-A3B model card.
They're card recommendations, not measurements, and they haven't
been tested here. Short answer up front: at n=6 tasks, a plausible
sampling effect can't be made visible as a pass-rate difference,
no matter how the replicates are arranged. Replicates can make
repeatability and failure shape visible. The plan below is built
for that, and it says so instead of promising a winner.

## The two sets, actual values

From QWEN_SAMPLING_DEFAULTS.md, verbatim from the card:

| Mode | temperature | top_p | top_k | min_p | presence_penalty | repetition_penalty |
|---|---|---|---|---|---|---|
| Thinking, precise coding tasks | 0.6 | 0.95 | 20 | 0.0 | 0.0 | 1.0 |
| Instruct (non-thinking) | 0.7 | 0.80 | 20 | 0.0 | 1.5 | 1.0 |

The card also lists a thinking set for general tasks (temperature
1.0, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 1.5,
repetition_penalty 1.0). This plan doesn't use it: the screening
tasks are coding tasks, so the precise coding set is the honest
thinking arm. Adding the general set would be a third arm and a
second question.

Three honesty notes before any run:

- This isn't a one-change experiment. The two arms differ in mode
  (thinking on or off), temperature (0.6 against 0.7), top_p (0.95
  against 0.80), and presence_penalty (0.0 against 1.5). Top_k,
  min_p, and repetition_penalty match. A difference between arms
  can't be credited to any single knob, and the report has to call
  it a bundle comparison.
- Whether the local llama.cpp build honors every parameter, under
  what names, is UNVERIFIED in the defaults file. The card itself
  warns that support varies by inference framework. If
  presence_penalty is silently ignored, the arms differ by less
  than the table says and nobody would know from pass counts.
  Checking the server config comes before spending batches.
- What the server runs today is UNVERIFIED. Neither set should be
  described as "the current default" until somebody reads the
  actual config. One of these arms may turn out to be a no-op
  change from current settings, which would make its batches
  replicates of the status quo. That's still useful, but it
  should be known in advance, not discovered afterward.

## Why the pass effect can't be visible at n=6

I reran `~/workspace/night-queue6/out/power_table.py` at n=6. Its
real output: the smallest detectable difference two-sided at alpha
0.05 is 6 tasks (100% of 6), reached only when all 6 discordant
pairs go the same way, p = 0.03125. One-sided it's 5 tasks
(83.3% of 6), also p = 0.03125, again only with every discordant
pair going one way. No alpha was preregistered, so this is a
reading aid, not a decision rule, and nothing here gets called
significant.

A sampling change that flips 1 or 2 of 6 tasks is a big effect by
any reasonable standard, and it's still invisible against run to
run luck in one batch per arm. Batch 1 passed 2/6 while v2 and v3
passed 1/6 (doc32), which is the size of wobble already on record,
and the queue 9 replicate variance notes report the same warning
from the literature, with transfer to this setup UNVERIFIED.

Replicates don't fix the task count. Running each arm 3 times on
the same 6 tasks measures how repeatable each arm is on those
tasks. It doesn't create 18 tasks, and pooling 18 task-runs per
arm into a sign test as if they were 18 independent tasks would
overstate what was measured. The same task flipping the same way
in every replicate is real information about that task. It isn't
six tasks' worth of information.

## How many replicates, honestly

For a pass-rate effect to reach even the power table's floor, the
discordant pairs have to number at least 6 and all go one way
(two-sided), or at least 5 and all go one way (one-sided). With
one replicate per arm there are only 6 task pairs, so that needs
a clean sweep. With R replicates per arm there are 6R task-run
pairs. How many of them come out discordant depends on the
discordance rate, which nobody has measured here, so I won't
invent one. The arithmetic, labelled as arithmetic: expected
discordant pairs equal 6 times R times the discordance rate, so
expecting 6 discordant pairs needs R of 1 if every pair is
discordant, 2 if half are, 3 if a third are, and 6 if a sixth
are. And expecting 6 discordant pairs still isn't enough, because
they also all have to go the same way, and because repeated runs
of one task aren't independent pairs. Treat those R values as a
floor under ideal conditions, not a recipe.

So, plainly: if the true effect flips 1 or 2 tasks out of 6,
there's no replicate count that makes it statistically visible at
n=6 tasks. More replicates shrink the luck in each arm's total on
these 6 tasks, and that's worth having, but the claim at the end
is still "on these 6 tasks, across R repeats, arm A passed X and
arm B passed Y," not "arm A is better."

## The plan

- Arms: thinking precise coding set and non-thinking set, values
  exactly as tabled above, on the frozen baseline config. Baseline
  means the same binary, truncation setting, prompts, and step
  limits for both arms. The sampling bundle is the only intended
  difference, and it's labelled a bundle.
- Replicates: 3 per arm if budget allows, 2 as a floor, same count
  for both arms, set before the first batch. That's the queue 8
  draft's proposal carried over, and it's a screening floor, not a
  power calculation. Budget is UNVERIFIED here.
- Cost: one batch has cost 56 to 93 min in the observed facts from
  doc32 and doc33 (v4 at 56 min with the prebuilt binary, v3 at
  92, v2 at 93), and not all arms cost the same, since v4's 56
  included no compile. Three replicates of two arms is 6 batches,
  which at that observed range is 336 to 558 min. That's range
  arithmetic on three observed batches, not a quote. Thinking mode
  plausibly runs longer per step than non-thinking, which would
  push its batches toward the dear end; size UNVERIFIED.
- Order: interleave arms across replicates (thinking, non-thinking,
  thinking, non-thinking, and so on) so lane or harness drift
  doesn't line up with one arm. Record binary build, config hash,
  lane, and the sampling values actually sent, per batch.
- Readout, set in advance: per-task pass counts across replicates
  for each arm (0 to 3, not just totals), total passes per arm
  across replicates, discordant task-run pairs, and failure shape
  counts under one frozen exit-status classifier: overflow with
  and without patch, format-error endings, empty patches, missing
  trajectories. Minutes and steps per batch alongside. Every
  batch that started gets reported, including crashes.
- Decision language, set in advance: the result can support
  "this bundle repeats better or worse on these 6 tasks," "this
  bundle's failures look like overflow rather than format errors,"
  and "this bundle costs more minutes." It can't support "thinking
  sampling is better" as a general claim, and a 1 or 2 pass total
  gap gets reported as a signal. If one arm sweeps the discordant
  pairs across all replicates, that's a strong signal worth a
  bigger task set, still not a significance claim at n=6.

## What would change this plan

If the server config check shows some parameters aren't honored,
the arms get redefined to what actually differs, before any batch
runs. If a larger screening set ever exists, the replicate count
question gets asked again against that n, because that's the
number that's actually binding. Until then, sampling is the
lowest information per minute item on the experiment menu, and
this plan is how to run it honestly if it's run anyway.
