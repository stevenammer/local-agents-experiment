# Next three Kaggle batches, ranked (queue 11, job 22)

Status: UNTESTED recommendation. Nothing here has run. n=6 is
screening throughout: signals, not evidence, and no single batch
below promotes or buries anything.

Sources:
- OPENED: `~/workspace/night-queue11/doc34.md` (the Kaggle table
  and its "Read:" line).
- OPENED: `~/workspace/night-queue10/out/EXPERIMENT_MENU.md`
  (ranked one-change experiments, written before v5 existed).
- OPENED: `~/workspace/night-queue10/out/ARM_COMPARISON_PLAN_v2.md`
  (what n=6 can support, discordant tables, promotion bar).

## Observed batches, restated so the ranking stands on them

Same model, 65536 window, 6 screening tasks, per doc 34:
- v2 compiled: 1/6 vault pass, overflow 3/6, 93 min.
- v3 compiled: 1/6 vault pass, overflow 5/6, 92 min.
- v4 prebuilt, truncation (4000 chars) ON: 3/6, overflow 2/6,
  56 min.
- v5 prebuilt, truncation OFF (control): 2/6, overflow 2/6,
  43 min. Two v5 tasks ended as clean submit with an empty patch.

Doc 34's read: overflow is the same with and without truncation
on the prebuilt binary, so the drop from v3 came from the binary
(both GPUs visible), not from truncation; 3/6 vs 2/6 is one
task. Flag, don't smooth: that read is the best available
explanation, and it's still one batch per cell. The binary
attribution rests on v3-to-v4 changing binary and truncation
together, then v5 removing truncation and holding overflow at
2/6. That's consistent with the binary story and also consistent
with run-to-run luck at n=6. Both statements belong in the file.

What v5 changed in the menu's ranking: the menu was written
before v5 and warned its baseline choice would move. It has.
Truncation now has a direct one-change test showing no overflow
difference, and clean-submit-empty showed up twice in v5, which
is a higher observed rate for that failure shape than the menu
had (it had "reported in earlier batches, denominator
unstated"). So the must-edit arm moves up, and a truncation
dose-response arm moves down: testing 8000 chars after ON-vs-OFF
showed no overflow difference buys little information per minute
unless someone argues the dose curve is non-monotonic, which
nobody has.

## Baseline and cost basis

Freeze the baseline as the v5 config: prebuilt binary,
truncation OFF, everything else as v5 ran it. Reasons: it's the
cheapest observed batch (43 min), truncation showed no overflow
benefit to justify carrying it as the default, and every arm
below is then one change against a config that actually ran.
Flag: 43 vs 56 min is one batch each, so "truncation OFF is
cheaper" is a signal, not a measured saving. The baseline pick
doesn't need that claim; it needs a frozen config, and v5 is the
one with the fewest unproven ingredients.

Costs come only from observed minutes, labeled as such. Prebuilt
batches observed: 43 and 56 min. So each batch below is budgeted
at 43 to 56 observed-minutes, and three batches at 129 to 168
observed-minutes total (3 x 43 = 129, 3 x 56 = 168; arithmetic
on observed values, not a quote). Direction notes: an arm that
stops runs early could land under the range, an arm that keeps
runs alive longer could land over it. Sizes are UNVERIFIED.
Compiled batches (92 and 93 min) aren't in the basis because no
batch below recompiles; if one has to, the budget is wrong and
should be restated before it runs, not after.

## The three batches, in order

### Batch 1: must-edit instruction (menu item 2, F4), ported onto v5

- One change: add the must-edit instruction block (change at
  least one non-test file, show `git diff --stat` before
  submitting, don't treat passing visible tests as proof nothing
  is missing) to the v5 config. Porting warning from the menu
  still applies: the queue 9 F4 file carries a 10000 char
  observation template, so the block gets ported onto v5, not
  the file copied over, or the run changes prompt and truncation
  together and stops being one-change.
- Why first: it targets the failure shape v5 actually produced
  twice (clean submit, empty patch, 2/6). A batch is likely to
  contain cases the change can act on, and the readout is
  legible: clean-submit-empty count, not just pass total.
- Cost: 43 to 56 observed-minutes, basis above. Extra steps
  from being told not to submit yet could add minutes;
  UNVERIFIED in size. It's a prompt change and nothing enforces
  it; say so in the batch record.
- Refutation: a clean-submit-empty still happens under the
  instruction, or empty patches vanish but passes don't move
  and the new patches are token edits that fail. The second
  outcome is worse than the first and shouldn't be reported as
  a win.

### Batch 2: step budget (menu item 1, F7), against v5

- One change: the step limit value only, justified from overflow
  budget math before it runs, with the justification written in
  the batch record. If the number can't be justified, the batch
  doesn't run on a guessed number.
- Why second: overflow is still 2/6 in both prebuilt batches,
  so it's the joint most frequent failure shape left. It ranks
  below must-edit because the mechanism is only partly sound
  (steps don't fill windows, observation tokens do) and because
  whether a patch survives a step-limit ending is UNVERIFIED
  until the submit flow is checked. If that check comes back
  "no patch survives," this batch drops below batch 3 and the
  order gets restated.
- Cost: 43 to 56 observed-minutes, basis above, direction
  plausibly cheaper since runaway runs stop earlier. Size
  UNVERIFIED.
- Refutation: overflow count doesn't drop, or it drops only by
  turning into step-limit endings with empty or failing patches
  and no pass change. That refutes "fixes overflow" and leaves
  at most "relabels overflow, maybe cheaper," which is a
  different and weaker claim.

### Batch 3: replicate the v5 control, unchanged

- One change: none, and that's the point. Flag it plainly: this
  isn't a one-change arm, it's the zero-change replicate the
  other two batches need in order to be readable. It goes third
  in run order but its result conditions how batches 1 and 2 get
  read, so it shouldn't be cut to save minutes.
- Why it earns its minutes: every comparison so far is one batch
  per cell, and the gaps being argued about are 1 task. A second
  v5 batch measures run-to-run wobble on the frozen baseline
  directly. If the replicate lands at 1/6 or 4/6, every 1-task
  "improvement" in batches 1 and 2 gets read as wobble. If it
  lands at 2/6 with the same failure shapes, 1-task moves are
  still not proof, but they're at least moves against a steadier
  floor. No other candidate buys that calibration.
- Cost: 43 to 56 observed-minutes, basis above. It's the one
  batch whose cost basis is its own config's observed 43 min,
  and even that is one observation.
- Refutation: a replicate doesn't refute a claim; it refutes
  overconfidence. A wildly different replicate (say overflow
  back at 4/6 or 5/6 on the same config) would refute the
  working assumption that the prebuilt config holds overflow at
  2/6, and that would matter more than either arm above.

## What didn't make the three, and why

- Format-forgiving (menu item 3, F6): the format-error base rate
  is at least once with no denominator, so a 6-task batch may
  contain no case for the change to act on. It stays next in
  line if a format-error ending shows up in batches 1 to 3.
- Window size (menu item 4): feasibility at roughly baseline
  minutes is still UNVERIFIED, and it's the item most likely to
  break the observed-minute budget. It jumps the queue only
  when feasibility is verified, per the menu.
- Spec packet (menu item 5): prep cost sits off the Kaggle
  meter and leak risk can inflate the readout. The arm design
  exists now (queue 11 job 20), but information per minute still
  ranks it below fixing failure shapes that show up 2/6.
- Truncation dose-response (8000 chars): ON vs OFF already
  showed no overflow difference. A middle dose answers a
  question nobody's evidence is asking yet.
- Sampling settings (menu item 6): no clean refutation in one
  batch at n=6. Last, as the menu had it.

## Stopping rule

- Stop an arm after its batch if its refutation condition hits.
  Don't re-run a refuted arm with a tweak and call the tweak the
  same arm; a tweak is a new one-change arm and it re-enters the
  ranking.
- Stop the sequence early if batch 3 (the replicate) shows the
  baseline itself is unstable: overflow 4/6 or worse, or vault
  passes swinging by 3 or more from v5's 2/6. In that case
  batches 1 and 2 can't be read against v5, and the next minute
  goes to understanding baseline variance, not to new arms.
- Stop promoting on single batches entirely. An arm that looks
  good in one batch earns a replicate, not a promotion. The
  promotion bar in the arm comparison plan (clean across
  repeats, no new failure shape, ranking survives dropping any
  single repeat, mechanism story fits the secondary numbers) is
  the bar; nothing in these three batches clears it alone.
- Hard budget stop: if cumulative spend passes 168
  observed-minutes (the top of the three-batch range) before all
  three finish, pause and restate the budget with the actual
  minutes. Don't let an overrun quietly become the new normal.
- If all three batches land with no failure-shape movement at
  all, that's a result, not a reason to keep buying batches.
  The next decision is then about the model or the window, and
  it gets made explicitly, not by drift.
