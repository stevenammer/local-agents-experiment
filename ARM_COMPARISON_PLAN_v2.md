# Arm comparison plan v2 (queue 10, job 19)

This updates the queue 8 draft with the real batch facts in doc32
and doc33. It isn't frozen and it doesn't bind any sealed run.
ROUND_21_KAGGLE_V4.md is NOT OPENED: it isn't in Drive and it isn't
local, so nothing below rests on it. Where doc33 characterises that
note, I say so and treat the characterisation as reported, not read.

## The facts this plan has to fit

All counts below are from doc32 and doc33, one batch each:

- Batch 1: 2/6 passes. Doc32 cites it for replicate variance.
  Whether its settings match v2 or v3 isn't stated in doc32 or
  doc33, so I don't treat it as a clean replicate of either.
- v2: 1/6 passes, overflow 3/6, 93 min.
- v3: 1/6 passes, overflow 5/6, 92 min.
- v4: 3/6 passes, 56 min. Two changes at once against the earlier
  batches: a prebuilt llama.cpp binary (no compile) and tool output
  truncation cut from 10000 to 4000 chars. Doc32's fail list shows
  2 of the 3 v4 failures labelled overflow, so overflow was 2/6 in
  that batch, derived from the fail list rather than stated as a
  count.
- v5: control, running when doc32 and doc33 were written. It's v4
  with truncation off and the same prebuilt binary. That part is
  the right design: one change against v4, so the binary is held
  fixed and truncation is the only intended difference.

Real trajectories also end in more shapes than pass and overflow:
doc33 reports `Submitted`, `ContextWindowExceededError`, and
`RepeatedFormatError` exit statuses, one overflow run with a
non-empty patch, one format-error ending that still left a
non-empty patch, and one trajectory file missing entirely. Any
comparison that reports only pass totals is hiding most of that.

## What n=6 can support, in numbers

I reran `~/workspace/night-queue6/out/power_table.py` at n=6. Its
real output: the smallest detectable difference two-sided at alpha
0.05 is 6 tasks, reached only when all 6 discordant pairs go the
same way, p = 0.03125. One-sided it's 5 tasks, also p = 0.03125,
again only with every discordant pair going one way. No alpha was
preregistered, so those p-values are a reading aid, not a decision
rule, and nothing at n=6 gets called significant in this plan.

Plainly: a 1 or 2 pass gap between arms on 6 tasks can't be told
apart from run to run luck with one batch each. Batch 1 at 2/6
against v2 and v3 at 1/6 is exactly the size of wobble we're
looking at, and the queue 9 replicate variance notes give the same
warning from the literature, with transfer to this setup
UNVERIFIED.

## Exactly what may be called evidence

Evidence here means a claim the recorded batches actually support,
stated at the scope they support it:

1. Descriptive counts inside one batch. "v4 passed 3/6 and took
   56 min in that batch" is evidence. So are v2 at 1/6 with
   overflow 3/6 in 93 min and v3 at 1/6 with overflow 5/6 in
   92 min. The scope is that batch, not the arm in general.
2. Existence. A task that passed once can pass under that setup.
   Overflow with a surviving patch happens. A format-error ending
   with a non-empty patch happens. A trajectory file can go
   missing. One observed case proves the shape exists; it says
   nothing about how often.
3. Config presence, where it was checked. Doc32 says the 4000 char
   truncation was applied and verified in the saved trajectory
   config for v4. That's evidence the config was in the run. It
   isn't evidence truncation changed any outcome.
4. Failure shape in a batch, counted the same way across batches.
   Overflow counts of 3/6, 5/6, and 2/6 are evidence about those
   batches. They become evidence about an arm only with replicates
   counted under one frozen classifier, which we don't have yet:
   doc33 shows the current guard misclassifies real overflow runs,
   so old and new class counts aren't comparable until everything
   is reclassified the same way.
5. A broken arm. If an arm crashes, overflows, or hands in empty
   patches on tasks where the control doesn't, across replicates,
   that's evidence against promoting it. Screening can rule things
   out more honestly than it can crown a winner.
6. Cost observed. 56, 92, and 93 min are what those batches took.
   They're evidence for budgeting a range, not for which change
   saved time, because v4 changed the binary and truncation
   together and compile time isn't separated out.

## What is signals only, never evidence

1. "Truncation helps." v4 at 3/6 against v2 and v3 at 1/6 is a
   signal. Two changes at once, one batch each, and a 2 pass gap
   is inside the wobble batch 1 already showed. Doc33 reports the
   v4 note itself says signal, not proof; that wording is reported,
   since the note is NOT OPENED here.
2. "The prebuilt binary made it faster" as a measured split. The
   56 min total is real, but how much is no-compile, how much is
   truncation changing step counts, and how much is luck isn't
   separated in doc32 or doc33.
3. Any ranking of arms that differ by 1 or 2 passes, and any claim
   that two arms are equally good because their totals match.
   Totals hide churn: report discordant pairs (both pass, control
   only, arm only, both fail) for every comparison.
4. The v5 result, whichever way it lands, as a decision. v5 against
   v4 is a clean one-change design and a single replicate each.
   If v5 comes back 1/6, that's a stronger signal for truncation,
   not proof. If v5 comes back 3/6, that doesn't prove truncation
   does nothing. One run can't decide it either way.
5. Overflow dropping from 5/6 to 2/6 as a truncation effect. Same
   confound, same single batches, plus the classifier problem in
   point 4 above.
6. Anything about sealed tasks, other models, or other task sets.
   Six screening tasks say nothing direct about any of those.

## How comparisons should run from here

- Freeze one baseline config and change one thing per arm against
  it. Porting an older config file as-is can smuggle in a second
  change: the queue 9 F4 file still carries the 10000 char
  observation template, so running it against v4 would change the
  prompt and remove truncation together.
- Replicate. The draft proposed 3 repeats per arm if budget allows,
  2 as a floor, the same count for every arm, set before the first
  run. That still stands, and it's a proposal, not a schedule:
  budget is UNVERIFIED here. Repeats on the same 6 tasks measure
  run to run variance; they don't turn 6 tasks into 18 tasks, and
  pooled repeat counts shouldn't be quoted as if they did.
- Interleave arms across repeats so lane or harness drift doesn't
  line up with one arm. Record binary build, config hash, and lane
  per run.
- Report every repeat that started, including crashes, overflows,
  format-error endings, empty patches, and missing trajectories,
  under the fixed exit-status classifier. Exclusions only under a
  rule written before scoring, listed by arm.
- The primary number is set in advance: total passes across all
  repeats, with the discordant table against the control beside
  it. Best repeat and best task subset don't decide anything.
- Secondary numbers (overflow count, empty patch count,
  format-error endings, steps, minutes) get reported for all arms,
  not just the one they flatter. A tiebreak rule, if one is used,
  gets written before scoring.

## Promotion bar, unchanged in spirit from the draft

Promotion isn't a significance claim; at n=6 it can't be. An arm
promotes only if it runs clean across repeats with no new failure
shape the control doesn't show, its total passes across repeats
aren't below the control's, dropping any single repeat doesn't
flip the ranking, and there's a mechanism story that fits the
secondary numbers (for truncation, overflow and step counts moving
the right way, not passes alone). Combining two changes that each
looked good makes a new arm that needs its own screening. If
nothing clears the bar, the control goes forward and that's a fine
outcome.

## Status

- OPENED: doc32.md and doc33.md in full; the queue 8 draft plan;
  queue 9 replicate variance notes; power_table.py, rerun at n=6.
- NOT OPENED: ROUND_21_KAGGLE_V4.md. Its contents are UNVERIFIED
  here and nothing above quotes it.
- UNVERIFIED: batch 1 settings, v5 result (still running when the
  docs were written), run budget for replicates, and whether
  sampling settings were held fixed across v2 to v5. If they
  weren't, every comparison above has one more confound than it
  already admits.
