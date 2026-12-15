# Arm comparison plan, DRAFT (queue 8, job 10)

DRAFT: this plan isn't frozen, isn't approved, and doesn't bind the
sealed run. It is a proposal for comparing arms F0, F1, F2, F3, and
T4k on the 6 screening tasks. The owner freezes the real version, or
throws this one out, before any arm is promoted.

## The arms, as configured in queue 7

- F0 is the control: verbatim templates plus step limit 60, wall time
  limit 1800 seconds, and environment timeout 120. Those limit keys
  are UNTESTED against mini-swe-agent.
- F1 adds one meter line to the observation template. Its variables,
  n_model_calls and elapsed_seconds, are UNVERIFIED, so F1 doesn't run
  until queue 8 job 1 settles the real names. A crashed F1 run would
  measure a template bug, not a meter.
- F2 swaps in a thin system and instance prompt, 201 words total.
- F3 adds one sentence telling the model to search first and read only
  the line ranges it needs.
- T4k lowers observation truncation from 10000 chars to 4000 chars,
  with head and tail at 2000 chars each.

Each arm is one config change from F0, proven by diff in queue 7.
None of them has been run. That's UNTESTED, and a config that parses
isn't a config that runs.

## What N=6 can and cannot support

The power table from queue 6, rerun for this draft, says it plainly.
At N=6, only a 6 to 0 discordant sweep reaches two-sided alpha 0.05,
with p = 0.03125. One-sided, a 5 to 0 sweep reaches it, also
p = 0.03125. No alpha threshold was preregistered, so those p-values
are a reading aid, not a decision rule.

So N=6 can support:

- spotting a broken arm, one that crashes, overflows, or hands in
  empty patches where F0 doesn't;
- spotting a huge effect, the kind that flips nearly every task;
- measuring cost and failure shape per arm: steps, wall time, tokens
  where usage exists, overflow count, empty patch count;
- deciding what not to promote.

N=6 cannot support:

- ranking arms that differ by 1 or 2 passes. One flip is a sixth of
  the set, and totals hide churn, so two arms can tie on passes while
  winning and losing different tasks;
- claiming two arms are equally good because their totals match;
- picking a winner from 5 arms on pass count alone. With 5 arms and 6
  tasks, the best looking arm is partly the luckiest arm, even if all
  five are identical underneath.

Report discordant pairs for every arm against F0: both pass, F0 only,
arm only, both fail. Totals without that table don't get quoted.

## Replicates

DRAFT proposal: run each arm 3 times on the same 6 tasks, if the
budget allows it. That's 5 arms times 6 tasks times 3 repeats, which
is 90 runs, and whether the lanes can carry 90 runs is UNVERIFIED
here. If they can't, 2 repeats is 60 runs and still beats 1, because
a single run per arm can't separate an arm effect from run to run
luck at all. What doesn't work is 1 repeat for some arms and 3 for
others, or extra repeats only for the arm that looks promising. Every
arm gets the same number of repeats, set before the first run.

Repeats on the same 6 tasks measure run to run variance. They don't
turn 6 tasks into 18 tasks, and the report shouldn't pool them as if
they did. The task count stays 6 no matter how many repeats run.

Order matters too. Don't run all of F0 first and all of T4k last if
the lane, the model build, or the harness might drift in between.
Interleave arms across repeats, and record the build, config hash,
and lane for every run. A run whose config doesn't match its arm
label gets excluded by a rule written before scoring, not by eye
afterward.

## How to avoid picking the best repeat

- The primary number per arm is set in advance: total passes across
  all repeats, out of 6 tasks times the repeat count, with the
  discordant table against F0 beside it. Best repeat, best task
  subset, and best lane aren't primary numbers and don't decide
  promotion.
- Every repeat that started gets reported, including crashes,
  overflows, and empty patches. A repeat only leaves the table under
  an exclusion rule written before the runs, such as a lane outage
  that killed every arm equally, and exclusions get listed by arm.
- Nobody adds a repeat because an arm is close, and nobody stops
  early because an arm looks decided. If more repeats are wanted,
  that's a new decision that applies to every arm still in play.
- Secondary numbers, steps, wall time, tokens, overflow and empty
  counts, are reported for all arms, not just the one they flatter.
  If the primary number ties and a secondary number breaks the tie,
  the tiebreak rule has to be written before scoring. DRAFT
  suggestion: fewer infrastructure and overflow failures first, then
  lower wall time, then F0 wins ties because it's the control.

## What would justify promoting an arm to the sealed run

Promotion isn't a significance claim. At N=6 it can't be. DRAFT
criteria, all of which have to hold:

1. The arm runs clean. No new crash, overflow, empty patch, or
   tool format failure shape that F0 doesn't also show, across all
   repeats. An arm that trades passes for breakage doesn't promote.
2. Its total passes across repeats aren't below F0's total, and the
   discordant table doesn't show it winning only where F0 already
   wins while losing F0's passes. Matching F0 with churn underneath
   is a warning, not a tie.
3. It wins or ties on the primary number without needing its best
   repeat. If dropping any single repeat flips the ranking, the
   ranking isn't stable enough to promote on.
4. There's a reason to believe the change helps on sealed tasks, not
   just on these 6. F3 and T4k aim at observation bulk, so their case
   rests on overflow and step counts moving the right way, not only
   on passes. F2's case rests on cost or steps dropping without
   passes dropping. F1's case rests on the meter rendering at all,
   since it isn't meant to change behavior; if F1 changes passes,
   that's a finding to explain, not a win to bank.
5. Only one arm promotes. If two arms clear the bar, the sealed run
   still gets one setup, chosen by the preregistered tiebreak, and
   the other arm's result gets reported as screening only. Combining
   two winning changes into a new arm and promoting the combination
   untested doesn't count. The combination is a new arm and it needs
   its own screening repeats.

If no arm clears the bar, F0 goes to the sealed run and that's a
fine outcome. Screening exists to stop bad changes, not to guarantee
a winner.

## What this draft doesn't settle

- UNVERIFIED: run budget, lane capacity, and wall time per run, so
  the repeat count is a proposal, not a schedule.
- UNVERIFIED: whether sampling settings are held fixed across arms
  and repeats. If they aren't, repeats measure sampling changes too.
- UNTESTED: every arm config, the F1 meter variables, and the F0
  limit keys.
- The sealed win rule, at least half the paid allowance per accepted
  change and no more than 2 passes fewer out of 14, is the sealed
  run's bar. It isn't the screening promotion bar, and this draft
  doesn't move it.

## Sources and status

- OPENED: doc30.md, job 10, for the assignment. DRAFT status is from
  the assignment itself.
- OPENED: ~/workspace/night-queue7/out/CONFIG_DIFF_TABLE.md, for what
  each arm changes and what's UNTESTED.
- OPENED and rerun: ~/workspace/night-queue6/out/power_table.py with
  N=6, for the 6 to 0 sweep finding and p = 0.03125.
- OPENED: ~/workspace/night-queue3/out/ONE_PAGE_STATUS.md, for the
  sealed win rule wording.
- OPENED: ~/workspace/night-queue5/out/RISK_REGISTER.md, item 14, for
  the replicate variance and best repeat risks.
- NOT OPENED: any run results for these arms. There aren't any in
  what I read, so no pass count in this draft is measured.
