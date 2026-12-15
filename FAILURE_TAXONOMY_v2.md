# Failure taxonomy v2 for small model coding runs (queue 9, job 18)

This updates the queue 8 taxonomy with two cases reported in doc 31
from the Kaggle v2 and v3 batches. Those batch records weren't
opened here, and ROUND_20_KAGGLE_V2_V3.md is NOT OPENED, so the new
cases are reported shapes, not checked counts. What's new or changed
is marked NEW or CHANGED. Everything else is carried over.

Field names below, like info.exit_status, info.submission, and
messages with extra.actions, are modeled from the queue 7 fixtures
and tool docs. They aren't verified against a real trajectory
capture, so every field name is UNTESTED until somebody opens a real
one and checks. The categories don't depend on the field names. The
grep patterns will.

## How to bucket a run

- Give each run one primary cause and, where it fits, one secondary
  cause. Write the order down instead of forcing a single label.
- Infrastructure and filing failures aren't model failures. They stay
  in the denominator and get reported, but they don't get counted as
  the model failing the task.
- If the trajectory is missing or truncated, the bucket is unknown,
  insufficient evidence. Don't guess a cause to fill the table.
- A pass with a suspicious signal, network commands, a hard coded
  answer, a deleted test, gets flagged beside the pass.

## 1. Context overflow

The run fills its context window and stops, or the server rejects a
request for length, before a submittable patch exists. Doc 31
reports this in 3 of 6 runs in one batch and 5 of 6 in another.
That's reported, UNVERIFIED here, and it doesn't say whether
overflow was primary or just present.

Signals: an error naming context length or prompt size in the run
record, usage totals climbing toward the window size, large
observations, and no submission at the end. Where a real run
records the error is UNTESTED. Overflow is about tokens, timeout is
about clocks. Record which one stopped the run.

## 2. Empty patch

The run ends and the captured patch has nothing in it. Split it,
because the splits mean different things:

- Never edited: no edit command, or every edit command failed.
- Edited but not captured: edits succeeded, or the agent committed,
  and then git diff came back empty. That's a filing bug until
  proven otherwise.
- Edited then reverted: edits undone by checkout, reset, or cleanup.

### 2a. NEW: Clean submit, empty patch, hidden tests

The run submits normally, with no error, and the patch is empty.
The reported shape is that the task text names failing tests that
aren't in the working tree, so the agent runs the visible tests,
sees them pass, and stops. That cause is a candidate, UNVERIFIED
until a trajectory is quoted. It could also be a filing bug, and
the two look identical from the patch alone.

Detection from a trajectory, in order:

1. The ending is a clean submit, not an error, overflow, or limit.
   In modeled fields, that's a submit command or a normal exit
   status, with info.submission empty or whitespace only. UNTESTED.
2. The patch file is empty, and no non-test file changed. If edits
   succeeded earlier, this isn't 2a, it's edited but not captured.
3. The agent ran tests and they passed. Look for test commands in
   the final steps with passing output, and no failing test run
   anywhere in the trajectory.
4. The tests named in the task text don't appear in the tree the
   agent explored. Check the file names and test names the agent
   listed or searched for against the names in the task text. If
   the agent never looked, that's weaker evidence, and the bucket
   stays empty patch, cause unknown.

Why it matters: this one isn't the model failing to fix code. It's
the setup telling the model, in effect, that there's nothing to
fix. Counting it as a plain model failure understates the model
and hides a fixable prompt or task packaging problem. The proposed
guard, requiring an edit and a diff stat before submit, targets
exactly this shape, but it hasn't been shown to work yet. UNTESTED.

## 3. Wrong patch

A non-empty patch exists, applies cleanly, and the hidden tests
fail. Signals: submission non-empty, patch applies, scoring line
shows FAIL with passed and failed counts. Sub-split only where the
scoring detail allows it. A patch that doesn't apply isn't a wrong
patch. It's an apply failure, under infrastructure or filing,
unless the model produced malformed diff text itself.

## 4. Tool format error

The model's output can't be turned into a command, or its command
can't be parsed, so steps burn without acting on the repo. Signals:
assistant steps with reasoning but no tool call, malformed tool
arguments, repeated parse or format errors, prose where a shell
command belongs. Count format error steps separately from total
steps.

### 4a. NEW: No-tool-call ending

CHANGED from v1: a prose reply with no tool call was one signal
inside category 4. It's now its own ending class when it's the
thing that ends the run, because the fix differs. A format error
mid-run may recover on the next step. A terminal prose summary
ends the run with whatever patch state exists at that moment,
which may be no patch at all. Doc 31 reports one run ending this
way, with an "action was not executed" message. Whether that's the
harness's exact wording, whether there's a retry, and what exit
status it records are all UNVERIFIED here. That's queue 9 job 2's
question, and this taxonomy doesn't presume its answer.

Detection from a trajectory, in order:

1. The final assistant message is prose, a summary or explanation,
   with no tool call attached. In modeled fields, that's a message
   with text content and an empty or missing extra.actions list.
   UNTESTED.
2. No submit command follows it, and the run record ends there,
   possibly with an error or format status rather than a clean
   exit. The exact field and wording are UNTESTED.
3. Earlier steps may look healthy. That's the tell that separates
   4a from a loop or overflow. The run didn't run out of room or
   repeat itself. It just stopped calling tools.
4. Check the patch state separately. If edits exist but were never
   submitted, the primary cause is 4a and the patch loss is
   secondary. If the patch is also empty, don't merge this into
   2a. In 2a the agent submitted. Here it didn't.

## 5. Loop

The model repeats itself without progress: same command, same
observation, same edit reverted and remade, same failing test rerun
unchanged. Signals: identical commands in consecutive steps,
identical observations, step count climbing while the diff doesn't
change. A rerun after a real edit isn't a loop. Loops usually end
as a step limit, wall time, or overflow. Bucket the loop as primary
when repetition consumed the budget.

## 6. Timeout and limits

A limit stops the run before submission: step limit, wall time, or
a single command timeout the model can't recover from. Signals:
step count at the configured limit, elapsed time at the wall limit,
a killed command, and no submission. Record which limit fired. A
run that submits a wrong patch just before a limit is a wrong
patch, not a timeout.

## 7. Infrastructure

The lane, server, harness, or scoring path failed, so the run never
had a fair chance. Signals: kernel or session death, server errors
unrelated to context length, model loading failure, missing
trajectory or patch files, scoring that errors before tests run,
patch capture diffing against the wrong base. Counted and reported
by lane. A lane with a high infrastructure rate isn't a cheap lane.

## 8. Unknown, insufficient evidence

The trajectory, patch, or scoring record needed to bucket the run
doesn't exist or doesn't say. Signals: missing files, truncated
logs, a score with no trajectory, signals pointing two ways. This
category is a finding, not a shrug. A batch with many unknowns has
a logging problem to fix before its pass count means much. Note
that 2a without a trajectory belongs here, not in 2a, because the
clean submit and the passing visible tests are exactly what the
trajectory would have to show.

## Flags that ride beside any bucket

- Egress: network commands or URLs that could reach the original
  fix. Doc 31 reports none found in the trajectories checked. The
  scanner's pattern limits apply, so the flag is check this, not
  proof either way.
- Gaming: hard coded answers, deleted or weakened tests, edits to
  scoring files. A pass with this flag stays suspect until checked.
- Contamination: any sign sealed material reached the run. That
  becomes the sealed protocol's incident procedure, not a taxonomy
  question.

## Sources and status

- OPENED: doc31.md, for the two new reported cases and the overflow
  counts, treated as reported and UNVERIFIED.
- OPENED: ~/workspace/night-queue8/out/FAILURE_TAXONOMY.md, the v1
  taxonomy this updates.
- OPENED: ~/workspace/night-queue7/out/fixtures/README.md, for the
  modeled trajectory shape and its UNTESTED warning.
- NOT OPENED: ROUND_20_KAGGLE_V2_V3.md and any real trajectory. No
  run has been bucketed with v2 yet. That's UNTESTED.
