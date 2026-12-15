# Spec-fed arm design (queue 11, job 20)

Status: UNTESTED design. No packet has been written for a real task
under this design, and no spec-fed batch has run.

Sources:
- OPENED: `~/workspace/night-queue9/out/SPEC_PACKET_TEMPLATE.md`
  (queue 9 template, itself UNTESTED and UNVERIFIED).
- OPENED: `~/workspace/night-queue10/out/EXPERIMENT_MENU.md`
  (spec packet ranked 5th there; prep cost and leak risk are why).
- OPENED: `~/workspace/night-queue11/doc34.md` (job text and the
  Kaggle table).
- NOT OPENED: the queue 7 spec quality checklist the template
  defers to. The template says the checklist wins on conflict, so
  anything below that conflicts with it is wrong until checked.

## The question the arm answers

Does a frontier-written packet, given to the small model alongside
the task, move vault passes or failure shape on the 6 screening
tasks? If it does, part of the gap is not knowing what to do. If
it doesn't, execution is the binding constraint at this packet
strength. That's the template's framing and I haven't changed it.
n=6 is screening: a signal, not evidence.

## What a packet may contain

Exactly the template's Part A sections, in order, for every task:
behavior wanted, criteria in behavior terms, where to look at one
pre-set pointer level, files that may be touched and files that
must not change (only where the issue or visible repo supports
it), existing signatures and names, edge case categories, and
visible constraints and conventions. The writer works from the
issue text and the visible repo only, hasn't seen the gold patch,
hidden tests, or any other arm's attempt or result, and freezes
the packet (hash or equivalent pin) before any spec-fed run.

## What a packet may not contain

The template's hard fails all stand: no code or transliterable
pseudocode or diff for the change, no exact lines plus what to
change them to, no root cause when finding it is the task, no
hidden-test inputs or expected values or edge values, nothing
only knowable from the gold patch, hidden tests, or a prior
attempt (including soft hints), and no edits after seeing any
arm's result. A failed packet is rewritten from the top, not
patched at the flagged sentence.

Three additions from the job text, stated plainly so they can't
drift:
- No hidden test contents, in any form, including reworded
  criteria copied from them. The template already bans this; the
  arm design repeats it because it's the easiest leak to rationalize.
- No task ids anywhere in Part A or in anything the small model
  sees. An id is an identifier that doesn't appear in the issue,
  so the template's identifier sweep should catch it, but the
  sweep only works if someone runs it. This rule is checkable by
  grep, so check it by grep.
- No code at all for the change, including "illustrative"
  snippets. Existing signatures copied from the issue or visible
  repo are names, not code for the change, and stay allowed under
  the template. If a signature needs a body to make sense, it
  doesn't go in.

## Departures from the template, flagged

1. Token cap alongside the word cap. The template sets a word cap
   in advance. This design also records Part A's token length in
   the small model's tokenizer if that's available, and in the
   writer's tokenizer either way, because packet tokens eat the
   same 65536 window the runs keep overflowing (2/6 in both v4
   and v5, per doc 34). A packet that helps by 1 pass and
   overflows 1 extra run hasn't obviously helped. Whether the
   small model's tokenizer is handy at packet-writing time is
   UNVERIFIED; if it isn't, record words and writer tokens and
   say so.
2. Pointer level recommendation. The template says set the level
   once and hold it, but doesn't pick one. This design recommends
   subsystem or file, not function, for the first batch, because
   function-level pointers sit closest to the diagnosis line.
   That's a recommendation, not a template rule, and whichever
   level is picked gets written down before the first packet.
3. Arm-level pairing. The template says same repo access, step
   limit, token budget, and tools as the comparison arm, with the
   packet as the only difference. This design names the
   comparison arm in advance: the frozen baseline batch config
   (whichever of v4 or v5 is frozen; that choice isn't made here)
   with the packet added and nothing else changed. Adding the
   packet changes prompt length, so it's one intended change with
   a known side effect on window pressure, and overflow count is
   a required secondary readout, not an optional one.
4. Every task gets a packet, including tasks that look clear.
   The template already says this. I'm repeating it as an arm
   rule because skipping clear tasks is the cheapest way to bias
   the arm, and it would happen by convenience, not by intent.

No other departures. If any of the four above contradicts the
queue 7 checklist (NOT OPENED), the checklist wins and this file
needs fixing.

## How the writing tokens are counted

- Count every frontier call that exists because of the packet:
  drafting, leak-test review, fresh-eyes review if a frontier
  model does it, and rewrites after a hard fail. Input and
  output tokens both count. A rewrite doesn't erase the first
  draft's tokens; the failed packet is part of the arm's cost.
- Count per task, then sum for the batch. Report the batch total
  next to the batch result, in the same table as vault passes
  and minutes. A spec-fed win that hides its writing cost isn't
  comparable to arms that don't have one.
- Replicates: packets are written once and frozen, so a replicate
  batch spends no new writing tokens. Report both views and
  don't mix them: total cost including the one-time writing, and
  marginal cost of one more replicate. Quoting only the marginal
  view flatters the arm; quoting only the total view punishes
  replicates for a sunk cost.
- Human time (fresh-eyes reading by a person, adjudicating
  borderline sentences) isn't tokens and doesn't convert to
  tokens. Report it separately in minutes if it's tracked, or
  say it wasn't tracked. Don't invent a conversion.
- How the provider meters cached or repeated input is
  UNVERIFIED here. Report gross tokens as metered and don't net
  anything out unless the metering rule is stated next to the
  number.

## Readouts, set in advance

Primary: vault passes out of 6, with the discordant table against
the frozen baseline (both pass, baseline only, spec-fed only,
both fail). Secondary, all reported: overflow count,
clean-submit-empty count, format-error endings, minutes, packet
word and token lengths, and total writing tokens. Leak tests from
the template's Part B run on every packet before the batch, and
a test that can't run counts as not run, not as passed.

## What would refute it

- Vault passes don't move against the baseline and failure shape
  doesn't improve. That refutes the strong claim that ambiguity
  is the binding constraint at this packet strength. It doesn't
  refute weaker claims (stronger packets, different pointer
  level), and it should be written as "not shown," not "specs
  don't help."
- Passes move only on tasks where Part B recorded borderline
  sentences kept, or where the subtraction test was closest to
  failing. That pattern says the packets leaked, and the win
  doesn't count until cleaner packets reproduce it.
- Overflow rises enough to eat the gain: for example passes up
  by 1 and overflows up by 2. That's the packet-length side
  effect winning, and it refutes this packet size, whatever it
  says about the idea.
- Writing tokens per extra vault pass come out worse than just
  running the frontier model on the task would have cost. That
  comparison needs the frontier-only cost measured, which it
  isn't here, so this refutation is UNVERIFIED until someone
  measures both sides. Don't assert it from vibes.
- A clean-submit-empty or format-error ending under a packet
  doesn't refute the arm by itself. Packets don't fix harness
  failures, and the experiment menu says so. Counting those
  against the spec claim would be smoothing in the other
  direction.

One batch refutes the strong version only. A 1-task swing either
way is inside the wobble the observed batches already show
(v4 3/6, v5 2/6 on a one-change control), so promotion or burial
on one batch would both be overclaims.
