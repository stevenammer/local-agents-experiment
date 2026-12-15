# Next arm ranking v2, after v5 to v8

Status: UNTESTED ranking. Nothing here has run except the arm
already in flight. n=6 is screening: signals, not evidence, and no
single batch below promotes or buries anything.

Flag first: doc 36 job 17 says re-rank the next five arms, then
names six: F4 must-edit, F11 repro-first, F7 step budget, F12
plan-then-edit, F9 submit gate, F6 format forgiving. That's six,
not five. I rank all six and flag the count mismatch rather than
dropping one quietly. If a five-arm list is wanted, the cut is the
bottom row, and the reason is stated there.

## What v5 to v8 changed

OPENED (doc 36): same harness, 65536 window, prebuilt binary,
truncation OFF, six screening tasks.

| run | model | vault pass | minutes |
|---|---|---|---|
| v5 | Qwen3.6-35B-A3B Q4_K_M | 2/6 | 43 |
| v8, exact repeat of v5 | same | 1/6 | 51 |
| v6 | Qwen3.5-9B Q4_K_M | 2/6 | 90 |
| v7, exact repeat of v6 | same | 2/6 | 75 |

Failure shapes across those runs (OPENED, doc 36): overflow, clean
submit with an empty patch (two in v8, one in v7), wrong patch,
timeout once for the 9B, rc 1 with no submit. Both models failed
the same four tasks every run. A must-edit arm on the v5 config is
already running as v9, one change (OPENED, doc 36).

Three consequences for ranking:

1. The baseline now has a repeat. v5 to v8 moved 2/6 to 1/6 with
   no change at all, so a one-task move in any arm below is inside
   observed wobble. Arms earn their minutes by moving a failure
   shape count, not by moving the pass total by one.
2. Clean-submit-empty is confirmed on the current baseline, twice
   in v8. That's a shape an arm can act on in most batches, which
   raises every arm that targets it and lowers arms aimed at
   shapes that didn't appear in v5 to v8.
3. No format-error ending is reported in v5 to v8 (OPENED, doc
   36). That doesn't prove the shape is gone. It does mean a
   format arm may spend a whole batch with no case to act on.

## Cost basis

Arms below are one change against the v5 config unless stated, so
the honest cost basis is the observed 35B-A3B batch minutes: 43
and 51 (OPENED, doc 36). Budget each arm at 43 to 51 observed
minutes. That's arithmetic on two observations, not a quote.
Direction notes: an arm that stops runs early could land under
the range, an arm that keeps runs alive or adds steps could land
over it. Sizes are UNVERIFIED. The 9B minutes, 90 and 75, aren't
the basis because no arm below is specified on the 9B. If one
moves to the 9B, its cost roughly doubles on observed minutes and
its ranking should be redone.

Information per minute here means: how often the target shape
shows up, how legibly its count moves at n=6, how clean the
one-change story is, and whether the arm can end runs earlier.
Pass totals are the weakest readout in every row.

## The ranking

### 1. F4 must-edit, already running as v9

- One change: must-edit instruction block ported onto the v5
  config (OPENED, doc 36). Prompt change, nothing enforces it.
- Cost: already being spent, so its marginal cost for ranking
  purposes is zero new minutes. Expected batch cost on the basis
  above is 43 to 51 minutes. Extra steps from being told not to
  submit yet could add minutes, UNVERIFIED.
- Why first: it targets the shape v8 produced twice, its readout
  is a count we already know how to take, and it's already paid
  for. Nothing else can beat free.
- What it would refute: if clean-submit-empty still happens under
  must-edit, the strong claim that the instruction stops empty
  submits is refuted. If empty submits vanish but vault passes
  don't move and the new patches are token edits that fail, the
  claim that it produces fixes rather than edits is refuted, and
  that's a worse shape, not a win. If the count falls and passes
  hold or rise, that's a signal worth a repeat, not evidence.

### 2. F11 repro-first

- One change: prompt text telling the agent the tests named in
  the task may not be in the working tree, and that it must write
  a small reproduction of the named behavior, run it, then fix
  (OPENED, doc 36 job 9). Prompt change, nothing enforces it.
  The config itself is a sibling job in this queue, NOT OPENED
  here, so this row ranks the idea as doc 36 states it.
- Cost: 43 to 51 observed minutes, direction plausibly dearer
  because reproduction writing adds steps before the fix.
  UNVERIFIED in size.
- Why second: it attacks the suspected root cause behind
  clean-submit-empty, not just the symptom. F4 says don't submit
  empty. F11 says build the missing evidence first. If the spec
  cause is real, F11 is the arm that can show it, because a
  reproduction that fails on unchanged code proves the work isn't
  done. It ranks below F4 only because F4 is already running and
  its result changes how F11 should be read. Flag: running F11
  before reading v9 wastes the overlap. Sequence matters more
  than the rank gap.
- What it would refute: if reproductions get written, fail as
  expected, and clean-submit-empty still happens, the claim that
  missing evidence causes empty submits is refuted, and the
  problem is follow-through instead. If agents can't write a
  reproduction that fails, that refutes the spec-cause story from
  the other side and points back at spec quality or capability.
  If empty submits fall but overflow rises because reproduction
  steps fill the window, the net claim is refuted even if the
  target shape improves.

### 3. F7 step budget

- One change: step limit value only. The queue 10 config sets 20
  against a baseline of 60, justified by overflow budget math at
  a 10000 char observation cap (OPENED, config header). Flag:
  v5 to v8 ran truncation OFF (OPENED, doc 36), so that math has
  to be redone against the actual observation cap on the v5
  config before this arm means anything. The cap value on the v5
  config is NOT OPENED here. Running the old number on the new
  baseline without redoing the math would be a guessed arm.
- Cost: 43 to 51 observed minutes, direction plausibly cheaper
  because runaway runs stop earlier. UNVERIFIED in size.
- Why third: overflow is still on the shape list in v5 to v8, so
  the target exists. But the mechanism is only partly sound,
  since steps don't fill windows, observation tokens do, and a
  few huge observations can overflow well under any step limit.
  It also trades away long legitimate runs. The queue 10 menu
  ranked it first when overflow was 3/6 to 5/6 (OPENED). Overflow
  counts for v5 to v8 aren't stated per run in doc 36, so I can't
  confirm it's still the most frequent shape. That missing count
  is exactly why it sits third instead of higher. UNVERIFIED.
- What it would refute: if overflow count doesn't drop, or drops
  only by turning into step-limit endings with empty or failing
  patches and no vault pass change, the claim that a step budget
  fixes overflow is refuted and at most it relabels overflow
  more cheaply. Whether a patch survives a step-limit ending at
  all is UNVERIFIED here and should be checked before spending
  the batch. If no patch survives, this arm drops below F12.

### 4. F12 plan-then-edit

- One change: prompt text that the first three steps are
  read-only and the fourth must be an edit attempt (OPENED, doc
  36 job 10). Prompt change, nothing enforces it. The config is
  a sibling job, NOT OPENED here.
- Cost: 43 to 51 observed minutes, no obvious direction.
  UNVERIFIED.
- Why fourth: it targets late or never editing, which overlaps
  the empty-patch family, but it's a blunter instrument than F4
  and F11. It forces an edit by step four whether or not the
  agent understands the task yet, so it can manufacture wrong
  patches, and wrong patch is already on the shape list. Its
  readout is also harder: first-edit step moving earlier is easy
  to see and proves little by itself. It earns a batch mainly if
  F4 and F11 show the agent understands but still doesn't edit.
- What it would refute: if first edits move earlier and vault
  passes or patch quality fall, the claim that earlier editing
  helps is refuted and premature editing is the cost doc 36 job
  10 warns about. If the agent ignores the step rule entirely,
  that refutes prompt-only step discipline as a lever, which is
  useful information for every other prompt arm. If nothing
  changes in shape counts, it refutes nothing strongly and the
  minutes bought little, which is the risk priced into fourth.

### 5. F9 submit gate

- One change: prompt text that submit is allowed only after a
  test command ran in the last five steps (OPENED, queue 11
  config header). Prompt change, nothing enforces it, whatever
  the name suggests.
- Cost: 43 to 51 observed minutes, direction plausibly dearer if
  ritual test runs add steps. UNVERIFIED.
- Why fifth: it overlaps F4's target with a weaker mechanism.
  The config header itself says a run can satisfy it and still
  submit empty, by running a passing visible test on unchanged
  code. That's precisely the suspected failure path, so this arm
  can look clean while the shape survives. It only becomes
  interesting if F4 fails in a way that suggests submit timing,
  not editing, is the problem, or as a cheap pairing check after
  F4 and F11 have reported.
- What it would refute: if clean-submit-empty persists under the
  gate, the claim that tying submit to a recent test run prevents
  empty submits is refuted. If empty submits fall only because
  runs burn steps on ritual tests and overflow or time out more,
  the net claim is refuted. A clean result with no empty submits
  refutes nothing and proves little, because the gate can be
  satisfied on unchanged code.

### 6. F6 format forgiving

- One change: raise the consecutive format error limit from the
  reported default of 3 to 5 (OPENED, queue 10 config header).
  Config value, not prompt text.
- Cost: 43 to 51 observed minutes, direction plausibly a bit
  dearer because runs that would have died early keep going and
  keep filling the window. UNVERIFIED in size.
- Why last, and why it's the cut if five is a hard limit: no
  format-error ending is reported in v5 to v8, so a six-task
  batch may contain no case for the change to act on. Earlier
  batches did show the shape at least once with no denominator
  (OPENED, queue 10 menu), so it isn't imaginary. It's just the
  lowest expected information per minute right now. It jumps the
  queue the moment a format-error ending reappears in v9 or any
  arm above, because then the base rate is current again.
- What it would refute: if format-error endings still occur at
  the raised limit, or convert into overflows instead of submits,
  the claim that two extra chances recover those runs is
  refuted. A batch with no format-error endings in either arm
  refutes nothing and teaches little, which is the whole reason
  for last place.

## Sequencing note

Rank isn't a schedule. The cheap order is: read v9, then F11 if
clean-submit-empty survives or if its root cause is still
untested, F7 after its math is redone for the truncation OFF
baseline and patch survival at the step limit is checked, then
F12 or F9 only if earlier results point at their mechanisms, F6
whenever the shape reappears. Every arm that looks good earns a
repeat before it earns belief, because v5 to v8 already showed a
one-task swing with no change at all.

## Source list

- OPENED: doc 36 (v5 to v8 table, shapes, v9 running, F11 and
  F12 definitions, six names under a five-arm heading).
- OPENED: queue 10 EXPERIMENT_MENU.md and ARM_COMPARISON_PLAN_v2.md
  (prior ranking, earlier overflow counts, format-error base
  rate).
- OPENED: queue 10 mini_F7_step_budget.yaml and
  mini_F6_format_forgiving.yaml headers; queue 11
  mini_F9_submit_gate.yaml header.
- NOT OPENED: F11 and F12 config files from this queue, per-run
  overflow counts for v5 to v8, observation cap on the v5 config,
  patch survival at a step-limit ending, v9 result.
