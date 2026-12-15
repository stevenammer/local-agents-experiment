# Experiment menu: ranked one-change experiments (queue 10, job 20)

Six candidate experiments on the 6 screening tasks, ranked by
information per Kaggle minute. Every one is one change against a
frozen baseline. Which baseline (v4 with truncation, or whatever
v5 shows) has to be picked before the first run and then held; an
experiment that quietly changes two things doesn't belong on this
list. The F4 plus F6 combination in doc33 job 10 is a combination,
not a one-change arm, so it isn't ranked here.

## Cost basis, stated once and used for every item

The only batch costs I have are from doc32 and doc33: v2 took
93 min, v3 took 92 min, v4 took 56 min. So one 6-task batch costs
somewhere in the 56 to 93 min range, and I give that range for
every experiment instead of inventing a point estimate. Two
warnings ride on the range. First, v4's 56 min included the
prebuilt binary with no compile, so not all arms cost the same:
an arm that needs a compile, a bigger window, or longer runs can
land above the range, and one that stops runs early can land
below it. Second, the range is three observed batches, not a
quote. Where an item plausibly pushes cost up or down, I say so
as a direction only. The size of the push is UNVERIFIED.

One batch per experiment is a signal, not proof, for every item
below. That's the n=6 limit from the arm plan: only a 6 to 0
discordant sweep reaches two-sided alpha 0.05 in the power table,
and no alpha was preregistered. So each refutation below refutes
the strong version of the claim ("this fixes the failure shape"),
not every weaker version. A result that merely fails to help in
one batch means "not shown," and it should be written that way.

## Ranking logic

Minutes are roughly the same per batch, so information per minute
mostly turns on four things, in this order:

1. How often the target failure actually shows up. A fix for a
   failure seen in half the runs teaches more per batch than a fix
   for one seen once, because the batch is more likely to contain
   cases the change can act on.
2. How legible the readout is at n=6. Failure shape counts
   (overflow, empty patch, format-error ending) move more legibly
   than pass totals, which wobble by 1 or 2 from luck alone.
3. Confounds and hidden prep. A change that also changes speed,
   memory, or task difficulty muddies its own readout. Prep that
   doesn't burn Kaggle minutes still costs somebody's time and can
   leak answers, so it counts against information per minute even
   though it doesn't show in the minute range.
4. Cost direction. An experiment that can plausibly end runs
   earlier buys its information cheaper; one that can stretch runs
   pays more for the same 6 tasks.

Observed failure frequencies behind the ranking, from doc32 and
doc33 only: overflow 3/6 in v2, 5/6 in v3, 2/6 in v4 (derived
from doc32's fail list). Empty patch on a clean submit was
reported in earlier batches (queue 9 taxonomy, from doc31,
UNVERIFIED here); v4's one empty patch came with an overflow, not
a clean submit. A `RepeatedFormatError` ending is confirmed in
real trajectories by doc33, at least once, denominator unstated.

## The ranked list

### 1. F7 step budget

- Tests: whether stopping runs at a step limit, before the window
  fills, converts overflow endings into endings with a usable
  patch, and what it does to minutes. One change: the step limit
  value, justified from overflow budget math as doc33 job 9 asks.
- Cost: 56 to 93 min for one batch, from the doc32 and doc33
  facts above. Direction: plausibly cheaper than baseline, since
  runaway runs stop earlier. Size of any saving is UNVERIFIED,
  and v4's 56 min already included the prebuilt binary, so the
  floor of the range isn't every arm's floor.
- Expected failure it fixes: context overflow, the most frequent
  observed failure (3/6, 5/6, 2/6). The mechanism is only partly
  sound, and it's worth saying so: steps don't fill windows,
  observation tokens do, so a few huge observations can overflow
  well under any step limit. F7 caps the slow fill, not the fast
  one.
- Refutation: overflow count doesn't drop, or it drops only by
  turning into step-limit endings with empty or failing patches
  and no pass change. Either result refutes "F7 fixes overflow"
  and leaves at most "F7 relabels overflow, maybe cheaper."
  Whether a patch survives a step-limit ending at all is
  UNVERIFIED until the submit flow is checked (doc33 job 5), and
  if it doesn't survive, this experiment drops down the ranking.

### 2. F4 must-edit

- Tests: whether one added instruction block (change at least one
  non-test file, show `git diff --stat` before submitting, don't
  treat passing visible tests as proof nothing is missing) stops
  clean-submit empty patches. The queue 9 F4 file's header is
  honest about it: UNTESTED, prompt only, nothing enforces it.
  Porting note: that file still carries the 10000 char observation
  template, so the block has to be ported onto the frozen baseline
  or the run changes prompt and truncation together.
- Cost: 56 to 93 min for one batch, same basis as above. No
  compile and no window change, so no obvious cost push either
  way; extra steps from being told not to submit yet could add
  minutes, UNVERIFIED.
- Expected failure it fixes: clean submit with an empty patch,
  where the task names failing tests that aren't in the tree and
  the visible tests pass. It does nothing for v4's empty patch,
  which came with an overflow.
- Refutation: a clean-submit empty patch still happens under F4,
  or empty patches vanish but passes don't move and the new
  patches are token edits that fail. The first refutes the strong
  claim directly. The second says the instruction produces edits,
  not fixes, which is a different and worse failure shape.

### 3. F6 format-forgiving

- Tests: whether raising `max_consecutive_format_errors` above its
  reported default of 3 lets runs that would end in
  `RepeatedFormatError` recover and submit. One change: that one
  value, justified by doc33 job 3 before it runs.
- Cost: 56 to 93 min for one batch, same basis. Direction:
  plausibly a bit dearer, since runs that would have died early
  keep going and keep filling the window. UNVERIFIED in size.
- Expected failure it fixes: the format-error ending doc33
  confirms in real trajectories, including one that still left a
  non-empty patch, which is exactly the run a few more chances
  might convert into a submit.
- Refutation: format-error endings still occur at the raised
  limit, or they convert into overflows instead of submits. A
  batch with no format-error endings in either arm refutes
  nothing and teaches little, which is why this ranks below F4:
  the observed base rate is at least once with no denominator, so
  a 6-task batch may contain no case for the change to act on.

### 4. Window size

- Tests: whether a larger context window, everything else frozen,
  cuts overflow and what it does to passes and minutes. This is
  the most direct attack on the most frequent failure, and on
  ceiling alone it would rank first.
- Cost: 56 to 93 min is the observed range, but this is the item
  most likely to break out of it. A bigger window can mean more
  memory pressure, slower steps, or runs that live longer before
  dying, and whether a bigger window is even feasible on the
  current setup is UNVERIFIED here (doc33 job 7 is still open).
  It also interacts with truncation: with 4000 char truncation on,
  the window fills slower, so the same window change tests
  something different depending on the baseline.
- Expected failure it fixes: overflow, 3/6, 5/6, and 2/6 in the
  observed batches. If overflow is really the binding constraint,
  this is where passes should move.
- Refutation: overflow count falls but passes don't move, which
  would say overflow was hiding wrong patches rather than causing
  failures, or overflow doesn't fall because runs expand to fill
  the bigger window. Either is valuable information; it just
  costs the most uncertain minutes to buy. If feasibility at
  roughly baseline minutes gets verified, this jumps to first.

### 5. Spec packet

- Tests: whether a frontier-written spec packet per task, given to
  the small model alongside the task, closes the gap, which would
  say the gap is mostly not knowing what to do rather than not
  being able to do it. The queue 9 template is UNTESTED and
  UNVERIFIED, and its leak rules are the whole game: a packet that
  names the fix tests transcription, not execution.
- Cost: 56 to 93 min of Kaggle time for one batch, same basis,
  plus packet writing time that doesn't burn Kaggle minutes but
  isn't free and isn't counted in the range. Ranked here because
  information per Kaggle minute flatters it: the real cost sits
  off the meter, and a leak confound can inflate the readout
  without showing up in any count.
- Expected failure it fixes: ambiguity failures, including tasks
  whose text names failing tests that aren't in the tree (doc32
  reports exactly that for one task). It fixes no harness failure:
  overflow, format errors, and missing trajectories all survive a
  perfect spec.
- Refutation: passes don't move with packets, which would say
  execution, not ambiguity, is the binding constraint, or passes
  move only on tasks where the packet came closest to the fix,
  which would say the packets leaked. The second refutation needs
  the template's leak tests actually run, or it can't be told from
  a genuine win.

### 6. Sampling settings

- Tests: whether a different official sampling set changes pass
  counts or failure shape on the screening tasks. The full plan
  is job 21; the short version is that the readout is diffuse.
- Cost: 56 to 93 min per batch, same basis, but one batch can't
  read this effect at all (see the sampling plan), so the real
  cost is several batches per arm before the information arrives.
  That's what sinks it on information per minute, not the batch
  price.
- Expected failure it fixes: none in particular, which is the
  problem. Sampling touches everything at once, so a pass change
  can't be tied to a failure shape, and the observed failures
  (overflow, empty patch, format-error ending) each have cheaper,
  more targeted experiments above.
- Refutation: there isn't a clean one at one batch. Identical
  totals wouldn't refute an effect and different totals wouldn't
  prove one, at n=6. An experiment with no refuting result in one
  batch ranks last by construction.

## What this menu doesn't do

It doesn't schedule anything, and it doesn't spend the v5 control
result before it exists. If v5 shows truncation wasn't the active
ingredient, the baseline choice changes and items 1 and 4 in
particular should be re-ranked against the new baseline. Costs
stay ranges until a batch with the prebuilt binary and no other
change gives a second point at the cheap end.
