# Failure taxonomy for small model coding runs (queue 8, job 15)

A way to bucket results by cause, so a pass count doesn't hide why
the failures failed. Each category gives the signal in a trajectory
that identifies it. Field names below come from the queue 7 fixtures
and tool docs, and the fixtures say their shape isn't verified
against a real trajectory. So every field name here is UNTESTED
until it's checked against a real capture. The categories don't
depend on the field names, but the grep patterns will.

## How to bucket a run

- Give each run one primary cause and, where it fits, one secondary
  cause. A run that overflowed after looping is overflow primary and
  loop secondary, or the other way if the loop clearly came first.
  Write the order down instead of forcing a single label.
- Infrastructure and filing failures aren't model failures. They stay
  in the denominator and get reported, but they don't get counted as
  the model failing the task. Excusing them silently overstates the
  model, and blaming them on the model understates it.
- If the trajectory is missing or truncated, the bucket is unknown,
  insufficient evidence. Don't guess a cause to fill the table. The
  first batch's empty patches had no saved trajectories, and that
  cause is still UNVERIFIED for exactly this reason.
- A pass isn't a failure category, but a pass with a suspicious
  signal, network commands, a hard coded answer, a deleted test,
  gets flagged beside the pass instead of buried under it.

## 1. Context overflow

The run fills its context window and stops, or the server rejects a
request for length, before a submittable patch exists.

Signals: an error naming context length or prompt size in the run
record, usage totals climbing toward the window size across steps,
observations in the truncated output_head and output_tail form with
large elided_chars, and no submission at the end. The queue 7
overflow fixture models exactly this shape, with modeled error
wording that isn't a provider quote. Where a real run records the
error is UNTESTED.

Don't confuse it with timeout. Overflow is about tokens, timeout is
about clocks, and a run can hit either one first. Record which.

## 2. Empty patch

The run ends, by submission or by stopping, and the captured patch
has nothing in it.

Signals: submission present but empty, or a diff with no changed
files, after steps that may or may not show edits. Split it three
ways, because they mean different things:

- Never edited: no edit command in the trajectory, or every edit
  command failed. That's model or tool format behavior.
- Edited but not captured: edit commands succeeded, or the agent
  committed, and then git diff or git status came back empty. The
  queue 7 git commit fixture models this. That's a filing bug until
  proven otherwise, and the planted edit check is how it gets proven.
- Edited then reverted: edits followed by checkout, reset, or
  cleanup commands that undo them. That's model behavior, sometimes
  the prompt's cleanup instruction working too well.

An empty patch that can't be split this way, because the trajectory
is missing, is unknown, not never edited.

## 3. Wrong patch

A non-empty patch exists, applies cleanly, and the hidden tests fail.

Signals: submission non-empty, patch applies, scoring line shows FAIL
with passed and failed counts, and the trajectory shows a submitted
fix the model believed in. Sub-split where the evidence allows:
wrong location, right location but wrong logic, incomplete fix that
handles one case, and fix that breaks something else. Those sub
splits need the scoring detail, and if scoring only gives pass or
fail, don't invent them.

A patch that doesn't apply at all isn't a wrong patch. It's an apply
failure, under infrastructure or filing, unless the model produced
malformed diff text itself, which is tool format.

## 4. Tool format error

The model's output can't be turned into a command, or its command
can't be parsed, so steps burn without acting on the repo.

Signals: assistant steps with reasoning text but no tool call, tool
calls with malformed arguments, repeated parse or format errors from
the harness, commands that are prose instead of shell, and submit
commands combined with other commands against the template's rule.
Count format error steps separately from total steps. A run with
many format errors and then a wrong patch is format primary if the
errors ate the budget, wrong patch secondary.

Reasoning that never ends in a tool call belongs here too, with a
note that it's reasoning length, not parsing. The signal is long
assistant content, no action, and the step or wall limit ending it.

## 5. Loop

The model repeats itself without progress: same command, same
observation, same edit reverted and remade, or the same failing test
rerun unchanged.

Signals: identical or near identical commands in consecutive steps,
identical observations returned, edit and revert cycles on the same
lines, and step count climbing while the diff doesn't change. A
rerun after a real edit isn't a loop. The test is whether anything
changed between repeats, in the repo or in the command.

Loops usually end as step limit, wall time, or overflow. Bucket the
loop as primary when the repetition is what consumed the budget, and
the limit that finally stopped it as secondary.

## 6. Timeout and limits

A limit stops the run before submission: step limit, wall time
limit, or a single command timeout that the model can't recover from.

Signals: step count at the configured limit, elapsed time at the
wall limit, command return codes or exception info showing a killed
command, and no submission. In the F0 config those limits are step
limit 60, wall time 1800 seconds, and environment timeout 120
seconds, all UNTESTED keys. Record which limit fired. They have
different fixes, and a wall time death on a slow lane says little
about the model.

A run that submits a wrong patch just before a limit is a wrong
patch, not a timeout. The limit only counts if it stopped the run.

## 7. Infrastructure

The lane, server, harness, or scoring path failed, so the run never
had a fair chance, or its result can't be trusted.

Signals: kernel or session death, server errors unrelated to context
length, model loading failure, network failure to the model endpoint,
missing trajectory or patch files, scoring that errors before tests
run, and patch capture that diffs against the wrong base. The empty
patch filing bug, if that's what it is, lives here once proven.

Infrastructure failures get counted and reported by lane. A lane
with a high infrastructure rate isn't a cheap lane. It's a lane that
wastes the runs it eats, and the comparison plan treats new
infrastructure shapes as a reason not to promote an arm.

## 8. Unknown, insufficient evidence

The trajectory, patch, or scoring record needed to bucket the run
doesn't exist or doesn't say.

Signals: missing files, truncated logs, a score with no trajectory,
or signals that point two ways with nothing to break the tie. This
category is a finding, not a shrug. A batch with many unknowns has a
logging problem that needs fixing before its pass count means much.

## Flags that ride beside any bucket

- Egress: network commands or URLs in the trajectory that could reach
  the original fix. Whether egress is blocked or logged per lane is
  UNVERIFIED, so the flag is check this, not proof of cheating.
- Gaming: hard coded answers for known inputs, deleted or weakened
  tests, or edits to scoring files. The hidden tests have rejected
  empty and gutted patches so far, and the hard coded cheat is still
  untried, so a pass with this flag stays suspect until checked.
- Contamination: any sign sealed material reached the run. That
  stops being a taxonomy question and becomes the sealed protocol's
  incident procedure.

## Sources and status

- OPENED: doc30.md, job 15, for the assignment and its category list.
- OPENED: ~/workspace/night-queue7/out/fixtures/README.md, for the
  three modeled shapes, clean pass, overflow, and git commit empty
  diff, and for the warning that the shape is UNTESTED.
- OPENED: ~/workspace/night-queue7/out/CONFIG_DIFF_TABLE.md, for the
  F0 limits and the submit command rule.
- OPENED: ~/workspace/night-queue5/out/RISK_REGISTER.md, items 11
  and 12, for the empty patch mystery and overflow.
- OPENED: ~/workspace/night-queue3/out/ONE_PAGE_STATUS.md, for empty
  changes, overflow counts, and the untried hard coded cheat.
- NOT OPENED: any real trajectory. No category count in this file is
  measured, and no real run has been bucketed with it yet. That's
  UNTESTED.
