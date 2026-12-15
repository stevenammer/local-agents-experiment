# F4 readout plan for v9 (queue 12 job 12)

Status: pre-declared before v9 returns. v9 results are NOT OPENED
here, and this plan doesn't peek at them. Doc 36 was OPENED for
this job. n=6 is screening: signals, not evidence. Anything below
called a signal is still only a signal.

## What v9 is, per doc 36

Doc 36 (OPENED) says v9 is the must-edit instruction block ported
onto the v5 config, one change, and that it's running now. The
exact block text, the v9 trajectories, and the v9 patches are NOT
OPENED here, and whether the one-change claim was verified by a
config diff is NOT OPENED here either. If that diff wasn't run,
the readout below reads a config bundle, not one change, and that
has to be said when v9 is reported.

## Baselines, fixed now

From doc 36 (OPENED), same harness, T1..T6:

- v5: 2/6 vault pass, T1 and T6, 43 minutes.
- v8, exact repeat of v5: 1/6 vault pass, T6, 51 minutes.
- v6 and v7 are the 9B runs. They aren't baselines for v9, since
  v9 sits on the v5 config, and they shouldn't be pooled into the
  comparison to make the band look tighter than it is.

The noise band is the v5 to v8 move: an exact repeat of the same
config moved the total by one task, 2/6 to 1/6, and the task that
flipped was T1. So a one-task move in either direction is already
known to happen with no change at all. That's the band v9 has to
beat, and it can't be narrowed after the fact by picking whichever
of v5 or v8 makes v9 look better. The baseline is the range 1/6
to 2/6, not a point.

## Clean-submit-empty counts, and a gap that has to be filled first

Doc 36 (OPENED) gives clean submit with an empty patch counts for
v8 (two) and v7 (one). It doesn't give the v5 count. The v5 count
is NOT OPENED here and isn't stated in doc 36, so it's flagged,
not guessed. That gap matters: v9's parent config is v5, so "count
down" needs the v5 number, and v8's two is a repeat's number, not
the parent's. The v7 count is a 9B run and isn't a baseline for
this readout at all; it's context that the shape isn't unique to
one model, nothing more.

Pre-declared fix: fill in the v5 clean-submit-empty count from the
artifacts on hand before v9 is read, using the same definition as
below. If it can't be filled, the readout can only compare against
v8's two, and it has to say so plainly instead of implying a v5
comparison happened. Don't backfill the definition after seeing v9.

Definition, fixed now: a clean-submit-empty is a run that submits
through the normal submit path and whose final patch is empty.
Count it per run, out of six. Secondary readouts, also fixed now
and taken from the must-edit checker spec in doc 36 job 3 (OPENED
as a spec; the checker itself is NOT OPENED here and its output is
UNTESTED in this job): whether git diff --stat was shown before
submit, whether it listed a non-test file, and whether the final
patch touched a non-test file. These say whether the instruction
was followed at all. A v9 that doesn't move them didn't deliver
the treatment, whatever the pass count does.

## The three outcomes, called in advance

Outcome A: clean-submit-empty count down and passes up.
Called a signal only if both halves clear the band: the empty
count falls to zero, down from v8's two and from the v5 count once
it's filled, and passes reach at least 3/6, one above the top of
the 1/6 to 2/6 baseline range. Even then it's a screening signal
that earns a repeat, not evidence the block works. If passes land
at 2/6, that's up from v8 but level with v5, inside the band, and
it's a wobble, not a signal, however the empty count moved. If the
empty count falls but only to one, that's a one-cell move of the
same size as the known repeat wobble, and it's a wobble too.

Outcome B: clean-submit-empty count down and passes flat.
Flat means passes stay inside 1/6 to 2/6. This is a wobble on
passes and, at best, a weak signal on behavior: the instruction
may have converted empty submits into real but wrong patches,
which is movement, not progress. It shouldn't be reported as the
arm working. What it earns is a look at whether the new patches
are wrong in a more fixable way, and it doesn't earn a claim. If
the empty count falls to zero and the secondary readouts show
non-test edits before submit, that's the strongest form of B, and
it's still B.

Outcome C: clean-submit-empty count unchanged.
Unchanged means two, matching v8, or matching the v5 count once
filled if that turns out to be the honest comparator, with the
comparator named in the report. This is no signal: the block
didn't move the shape it targets, and a pass total inside 1/6 to
2/6 alongside it is wobble. If passes jump to 3/6 or more while
the empty count doesn't move, that isn't outcome A and mustn't be
relabeled as one after the fact; it's an unclassified result that
needs its own repeat before anyone says why it happened.

Anything outside A, B, and C as defined here, for example empty
count up, or passes at 0/6, gets reported as what it is, with the
harm shapes named. Don't stretch the definitions to fit.

## Per-task and harm checks, fixed now

Which tasks flip matters, not just the total. A gain on T1 alone
is the weakest gain available, because T1 is the task already seen
flipping between exact repeats. A gain on one of T2..T5, which
haven't had a vault pass in any of the four runs doc 36 reports
(OPENED), is the gain that would mean something at screening
level. Losing T6, which has passed every time, offsets a gain
elsewhere and has to be reported in the same breath, not netted
away.

Harms to report alongside, whatever the outcome: overflow count,
timeout count, rc 1 with no submit count, wrong-patch count, and
minutes, each against v5 and v8 where doc 36 or the artifacts give
them. The obvious harm for a must-edit block is forced junk edits:
empty submits converted to wrong patches, or steps burned showing
diffs until the run overflows. If passes rise and harms rise too,
both halves go in the report. Minutes for v5 and v8 are 43 and 51
per doc 36 (OPENED); a v9 far outside that range is a cost fact,
not a footnote.

## What one v9 run can't settle

One run of six tasks can't separate the block's effect from the
one-task wobble already measured between v5 and v8. A signal under
outcome A earns exactly one thing: a repeat of v9, read against
this same plan, before any stronger word is used. It doesn't earn
pooling v9 with v5 and v8 as if they were the same arm, and it
doesn't earn a claim about other tasks or other models. T3..T6 are
one repo's tasks per doc 36 (OPENED), so even a clean v9 isn't six
independent draws. If v9 comes back a wobble, that doesn't prove
the block is useless either; at n=6, a real one-task effect and
noise look the same, and the honest sentence is that this screen
can't tell them apart.
