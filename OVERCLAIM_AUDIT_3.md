# Overclaim audit 3: docs 32 and 33 (queue 10, job 23)

Scope: I read doc32.md and doc33.md in full.
ROUND_21_KAGGLE_V4.md is NOT OPENED: it isn't in Drive and it isn't
local, so I can't check its sentences, its numbers, or even that
it says what doc33 says it says. Doc33 reports that the v4 note
says "signal, not proof." If it does, that's the right label, and
it's the standard the rest of this audit holds both docs to. But
the wording itself is UNVERIFIED here, and nothing below quotes
that file. A sentence is flagged when it claims more than the
evidence in these two docs supports. It may still be true. It just
isn't shown here.

## Doc32, flagged

1. "Result decides whether truncation helps." It doesn't, and it
   can't. v5 against v4 is a clean one-change design (truncation
   off, same prebuilt binary) and it's still one batch against one
   batch on 6 tasks. Doc32's own caveat says replicate variance is
   large, and batch 1 at 2/6 against v2 and v3 at 1/6 shows a
   1 pass wobble on record. A v5 result can shift the signal; one
   run can't decide the question either way. Rewrite: "Result is
   the first one-change read on whether truncation helps. One
   batch each, so it's a signal, not a decision."

2. "Caveat: one run; replicate variance is large (batch 1 passed
   2/6)." The caution is right and the evidence for "large" is
   thin: one earlier batch at 2/6 against later batches at 1/6,
   with batch 1's settings not stated in either doc. If batch 1
   ran different settings, it isn't a replicate and the variance
   claim loses its only cited support. Rewrite: "Caveat: one run.
   Batch 1 passed 2/6; if its settings matched, that's replicate
   wobble the size of the v4 gap. Settings UNVERIFIED here."

3. The time comparison by layout: v4 at "56 min total" set against
   "v2: 1/6, overflow 3/6, 93 min. v3: 1/6, overflow 5/6, 92 min."
   No sentence says the prebuilt binary saved the time, but the
   layout invites that reading, and v4 changed two things at once:
   binary and truncation. Truncation can change step counts and
   therefore minutes, and compile time isn't separated out.
   Rewrite: add "56 min is the batch total with both changes in;
   the split between no-compile, truncation, and luck isn't
   measured."

4. "applied, verified in saved trajectory config." Narrow and
   probably true, but it verifies the config was present in the
   run. It doesn't verify every observation was actually truncated
   in flight, and it says nothing about effect. Quoted downstream
   without its scope, it will grow. Rewrite: "config present in
   the saved trajectory, verified; per-observation truncation and
   any effect UNVERIFIED."

5. "S7 arm A interview-coach task (Sonnet): vault FAIL,
   251,673 tokens, 15 calls. Spec names failing tests not in the
   tree." The counts are descriptive and fine. The last sentence
   sits where an explanation goes, and one run of a different
   model on one task can't carry "the spec is why it failed," for
   Sonnet or by extension for the local model. Rewrite: "Spec
   names failing tests not in the tree, noted as a candidate
   cause; one run, cause UNVERIFIED."

6. The title and closing line state a merge, a commit, and a
   public note ("Public note: GitHub d8422ac
   (ROUND_21_KAGGLE_V4.md)"). Nothing local lets me check any of
   it, and the note is NOT OPENED. Fine as a status note; it
   shouldn't be quoted downstream as checked, which is exactly
   what doc33 then does when it tells the reader to open it.
   Rewrite: "reported merged and published; UNVERIFIED from local
   files."

## Doc33, flagged

7. "RepeatedFormatError (this one is the no-tool-call path you
   described: 3 consecutive format errors...)". The exit status
   shows the run ended after consecutive format errors. It doesn't
   by itself show each error was a no-tool-call reply rather than
   a malformed call or an unknown tool, and the doc doesn't quote
   the trajectory messages that would settle it. The interpretation
   may be right; the exit status alone doesn't prove it. Rewrite:
   "RepeatedFormatError, consistent with the no-tool-call path;
   whether each error was no-tool-call or malformed is UNVERIFIED
   until the messages are quoted."

8. "Real trajectories end with info.exit_status values: Submitted,
   ContextWindowExceededError, RepeatedFormatError". Read as a
   complete list, it overclaims: no count or denominator is given,
   and the same bullet reports a trajectory file missing entirely,
   which by definition has no exit status. Rewrite: "In the
   trajectories checked so far, exit_status values seen are..."
   with the count.

9. "Queue 9 merged: 118 tests OK." Passing tests show the tools
   pass their own tests. Doc33 itself then shows why that isn't
   enough: empty_patch_guard misclassified real overflow runs. A
   tool can be 118-tests green and wrong on the first real
   trajectory, and in this doc, one was. Rewrite: "Queue 9 merged;
   its 118 tests passed. That doesn't show the tools are right on
   real trajectories, and the guard below wasn't."

10. "New repo file you can open: ROUND_21_KAGGLE_V4.md (v4 result;
    read it before jobs 9, 18, 19)." From here the file is NOT
    OPENED and its existence and contents are UNVERIFIED. Telling
    jobs to read it before starting builds three jobs on an
    unchecked premise. Rewrite: "A repo file ROUND_21_KAGGLE_V4.md
    is reported to hold the v4 result. If you can't open it, mark
    NOT OPENED and work from docs 32 and 33 only."

11. "Results so far: v2 1/6, v3 1/6, v4 3/6 hidden-test passes".
    The parenthetical does admit v4's two changes, which is good.
    What's missing is everything that keeps the counts honest:
    overflow counts, minutes, one batch each, and the conditions
    v2 and v3 ran under. As written it's the sentence most likely
    to be quoted alone, and alone it reads as a ranking. Rewrite:
    add "one batch each; overflow 3/6, 5/6, and 2/6; 93, 92, and
    56 min; v4 changed binary and truncation together."

12. "A control run (v5, shortened output OFF) is running." True as
    status, but paired with doc32's "decides," it loads one run
    with more weight than it can carry. See item 1. The control
    design is right; the expected verdict is the overclaim.

13. Job 9 premise: "a step limit that stops runaway runs before
    the window fills". Steps don't fill windows, observation
    tokens do. A run can overflow in a few steps on huge
    observations, well under any step limit, so the premise
    promises a guarantee the mechanism can't give. Rewrite: "a
    step limit that stops slow-filling runaway runs; fast fills
    from large observations are a separate shape."

14. Job 21 premise: "how many replicates are needed for the effect
    to be visible at n=6." This presupposes some replicate count
    makes a sampling effect visible at n=6 tasks. The power table
    says otherwise for any plausible effect: at n=6 only a 6 to 0
    discordant sweep reaches two-sided alpha 0.05, and replicates
    on the same tasks don't add tasks. Rewrite: "how many
    replicates are needed, and whether any count makes the effect
    visible at n=6."

15. Job 8 premise: F6's value "justified by job 3." That's a plan,
    stated where a fact will be read later. Until job 3 lands, the
    value is unjustified, and if job 3 comes back inconclusive the
    config inherits a justification that never happened. Rewrite:
    "value to be justified by job 3, or marked UNVERIFIED if job 3
    can't justify it."

## What didn't get flagged

Fair is fair. These sentences claim only what they can carry:

- Doc32: "Caveat: one run" and the replicate variance warning,
  whatever item 2 says about the word "large." The instinct is
  exactly right and it's placed where a reader will see it.
- Doc32: "Correction: my 22:37 to 23:06 'still running' updates
  were wrong (pgrep matched its own shell)." A plain correction
  with the cause named. Nothing to fix.
- Doc32's pass and fail lists, with task ids and overflow labels.
  Counts with denominators, scoped to the batch. The 2/6 overflow
  count for v4 is derivable from the fail list even though it
  isn't stated as a count.
- Doc32: "v5 ... CONTROL: v4 with T4k off, same prebuilt binary."
  The design description is precise. Only the verdict expected
  from it overclaims.
- Doc33's misclassification examples: an overflow run with an
  empty patch classified ERROR, one with a patch classified
  HAS_PATCH, a missing file that should say MISSING. Concrete,
  checkable, and scoped to the runs observed. This is what
  evidence looks like, and it's also what item 9 says the test
  count isn't.
- Doc33 job 10: "label it a COMBINATION (not a one-change arm)".
  The right discipline, stated before the config exists.
- Doc33 job 12: "Do not claim significance at n=6". Correct, and
  the power table backs it.
- Doc33's "signal, not proof" characterisation of the v4 note,
  as a standard. The note itself is NOT OPENED, so I can't verify
  it says that; if it does, both docs should be held to it, and
  item 1 is where doc32 breaks it.

The pattern across both docs is the same as the last two audits:
the counts are honest and the verbs are where the overclaim
lives. "Decides," "verified," "justified," and "visible" each
promise a verdict the batches haven't delivered yet. The fixes
are mostly one clause each, and doc32's own caveat already
contains the honest version of its headline claim.
