# Failure taxonomy v3 for small model coding runs (queue 10, job 2)

This updates the queue 9 taxonomy (v2) with what doc33 reports
from running the tools on real trajectories: real runs end with
info.exit_status values "Submitted",
"ContextWindowExceededError", and "RepeatedFormatError". One
RepeatedFormatError run still left a non-empty patch, one
ContextWindowExceededError run had an empty patch and another
had a non-empty patch, and one trajectory file was missing
entirely. Those are doc33's reported shapes, cited as such. The
real trajectories weren't opened here, so counts beyond what
doc33 states are UNVERIFIED, and no run has been bucketed with
v3 yet. That's UNTESTED. What's new or changed is marked NEW or
CHANGED. Everything else is carried over from v2.

Field names below, like info.exit_status, info.submission, and
messages with extra.actions, are modeled from the queue 7
fixtures and tool docs. CHANGED: the three exit_status values
above are now reported from real runs in doc33, so those strings
aren't modeled guesses anymore. Where they sit in a real file,
and every other field name, is still UNTESTED here because no
real trajectory was OPENED for this version. The categories
don't depend on the field names. The grep patterns will.

The guard classes named below are empty_patch_guard.py v2
(queue 10, job 1), which classifies by info.exit_status first:
ContextWindowExceededError with an empty patch is
OVERFLOW_EMPTY, with a patch it's OVERFLOW_WITH_PATCH,
RepeatedFormatError is FORMAT_ERROR_END either way, a missing
trajectory file is MISSING, and Submitted splits into HAS_PATCH
or CLEAN_SUBMIT_EMPTY by whether the patch is empty.

## How to bucket a run

- Give each run one primary cause and, where it fits, one secondary
  cause. Write the order down instead of forcing a single label.
- Infrastructure and filing failures aren't model failures. They stay
  in the denominator and get reported, but they don't get counted as
  the model failing the task.
- If the trajectory is missing or truncated, the bucket is unknown,
  insufficient evidence. Don't guess a cause to fill the table.
  NEW: the guard now says MISSING for a missing trajectory file
  instead of ERROR, so this case can't hide inside a generic
  error count. See section 7a.
- A pass with a suspicious signal, network commands, a hard coded
  answer, a deleted test, gets flagged beside the pass.
- NEW: how a run ended and whether its patch scores are two
  different facts, and both get reported. An overflow or
  format-error ending with a patch that passes is still a pass
  for scoring, and it's still an overflow or format-error
  ending for diagnosis. Collapsing either fact into the other
  is how a batch summary starts lying.

## 1. Context overflow

The run fills its context window and stops, or the server rejects a
request for length, before a submittable patch exists. Doc 31
reports this in 3 of 6 runs in one batch and 5 of 6 in another.
That's reported, UNVERIFIED here, and it doesn't say whether
overflow was primary or just present.

Signals: an error naming context length or prompt size in the run
record, usage totals climbing toward the window size, large
observations, and no submission at the end. Where a real run
records the error is UNTESTED, except that doc33 reports
info.exit_status "ContextWindowExceededError" on real runs.
Overflow is about tokens, timeout is about clocks. Record which
one stopped the run.

CHANGED: overflow now splits by patch state, because doc33
reports both shapes on real runs and they mean different things
for scoring.

### 1a. Overflow, empty patch (OVERFLOW_EMPTY)

Detection: info.exit_status is "ContextWindowExceededError"
and the patch file is empty or whitespace only. Nothing exists
to score, so for scoring this run can't pass. For diagnosis
it's a context budget failure first: the window filled before
any edit survived. Whether the model was close to a fix is
unknown from the ending alone, so don't soften it into a wrong
patch or harden it into a capability verdict.

### 1b. NEW: Overflow with a patch (OVERFLOW_WITH_PATCH)

The run hits the context limit, but a non-empty patch file
exists anyway. Doc33 reports one such run, which the old guard
called HAS_PATCH.

Detection, in order:

1. info.exit_status is "ContextWindowExceededError". That
   string is the detection, not a guess from message wording.
   Spelling variants with separators are a guard tolerance,
   UNVERIFIED against real files.
2. The patch file has non-whitespace in it. Report the patch
   byte count beside the class, since a tiny patch and a large
   one aren't the same evidence.
3. The run didn't submit. If it had, the exit status would be
   "Submitted" instead, per doc33's reported values. What the
   submit flow does internally is a separate verification job
   and is NOT OPENED here, so that inference is UNVERIFIED
   beyond doc33's naming.

Scoring meaning: a patch that survives an overflow can still be
scored. The patch file is what scoring sees, and it exists, so
running the hidden tests on it is fair and the result counts.
If it passes, it's a pass. Refusing to score it would throw
away real evidence about the model, and counting it as an
automatic fail would punish the model for a budget limit after
it had already produced the work.

Why it must be reported separately anyway:

- Merged into HAS_PATCH, it hides the overflow rate. A batch
  could look like clean submits while most runs are actually
  dying against the window, and the fix that matters, a bigger
  window, shorter observations, or a step budget, never gets
  argued for because the number that would argue for it isn't
  in the table.
- Merged into OVERFLOW_EMPTY, it hides scoreable output and
  understates what the model produced. Two arms with the same
  overflow count could differ a lot in how often a patch
  survives, and that difference is information.
- The patch wasn't submitted by the agent, so it may be
  unfinished in ways a submitted patch usually isn't: edits
  half applied, tests never rerun after the last edit, a fix
  the agent would have revised with one more step. That's a
  possibility to keep in mind when reading a pass or a fail
  from this bucket, not a verified property of any real run.
  UNVERIFIED.
- For arm comparisons, the overflow rate is OVERFLOW_EMPTY
  plus OVERFLOW_WITH_PATCH over all runs, and the pass rate
  counts passes from this bucket with the class shown beside
  them. Reporting both numbers is what keeps a one-change
  experiment honest: an arm that trades overflow endings for
  clean submits should show it, and an arm that only converts
  empty overflows into patch-carrying ones should show that
  too, without either being dressed up as the other.

## 2. Empty patch

The run ends and the captured patch has nothing in it. Split it,
because the splits mean different things:

- Never edited: no edit command, or every edit command failed.
- Edited but not captured: edits succeeded, or the agent committed,
  and then git diff came back empty. That's a filing bug until
  proven otherwise.
- Edited then reverted: edits undone by checkout, reset, or cleanup.

### 2a. Clean submit, empty patch, hidden tests

The run submits normally, with no error, and the patch is empty.
The reported shape is that the task text names failing tests that
aren't in the working tree, so the agent runs the visible tests,
sees them pass, and stops. That cause is a candidate, UNVERIFIED
until a trajectory is quoted. It could also be a filing bug, and
the two look identical from the patch alone.

CHANGED: doc33 reports "Submitted" as the real exit_status for
a normal ending, so a clean submit is now detected by that
value first, with the modeled signals below as fallback. What
"Submitted" guarantees about the patch capture is UNVERIFIED
here; the submit flow is a separate verification job, NOT
OPENED for this taxonomy.

Detection from a trajectory, in order:

1. The ending is a clean submit, not an error, overflow, or limit.
   That's info.exit_status "Submitted" on real runs per doc33,
   or, in modeled fields, a submit command or a normal exit
   status, with info.submission empty or whitespace only. The
   modeled half is UNTESTED.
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

NEW note on Submitted itself: "Submitted" describes how the run
ended, not whether the patch is right. A Submitted run with a
patch is HAS_PATCH and still needs scoring; it can be a wrong
patch under section 3. A Submitted run without a patch is
CLEAN_SUBMIT_EMPTY and lands here. Don't read Submitted as
passed, and don't read a non-Submitted ending as failed when a
patch exists. Sections 1b and 4b are exactly the cases where
that shortcut breaks.

## 3. Wrong patch

A non-empty patch exists, applies cleanly, and the hidden tests
fail. Signals: submission non-empty, patch applies, scoring line
shows FAIL with passed and failed counts. Sub-split only where the
scoring detail allows it. A patch that doesn't apply isn't a wrong
patch. It's an apply failure, under infrastructure or filing,
unless the model produced malformed diff text itself.

CHANGED: a patch from an OVERFLOW_WITH_PATCH or FORMAT_ERROR_END
run that fails the hidden tests is a wrong patch for scoring
and keeps its ending class for diagnosis. Both labels ride on
the same run. Neither replaces the other.

## 4. Tool format error

The model's output can't be turned into a command, or its command
can't be parsed, so steps burn without acting on the repo. Signals:
assistant steps with reasoning but no tool call, malformed tool
arguments, repeated parse or format errors, prose where a shell
command belongs. Count format error steps separately from total
steps.

### 4a. No-tool-call ending

A prose reply with no tool call is its own ending class when it's
the thing that ends the run, because the fix differs. A format
error mid-run may recover on the next step. A terminal prose
summary ends the run with whatever patch state exists at that
moment, which may be no patch at all. Doc 31 reports one run
ending this way, with an "action was not executed" message.
Whether that's the harness's exact wording and whether there's a
retry are UNVERIFIED here. CHANGED: doc33 now reports what exit
status the repeated version of this records, which is section
4b. A single prose ending that never reaches the repeat limit
may still record something else, and that's UNVERIFIED.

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

### 4b. NEW: Repeated format error ending (FORMAT_ERROR_END)

The run ends because format errors repeat past the harness's
limit. Doc33 describes this as the no-tool-call path, 3
consecutive format errors, and reports info.exit_status
"RepeatedFormatError" on real runs, including one run that
still left a non-empty patch. The limit value and where it's
set are doc33's report here, not independently verified; that's
a separate verification job, NOT OPENED for this taxonomy.

Detection, in order:

1. info.exit_status is "RepeatedFormatError". That's the
   detection. It outranks the patch state: this class applies
   patch or no patch, and the patch byte count is reported
   beside it so a reader can tell whether anything exists to
   score.
2. Don't require an empty patch, and don't require prose in
   the final message. Requiring either would re-create the old
   misclassification doc33 reports, where a format-error ending
   with a patch looked like a plain HAS_PATCH.
3. Keep it distinct from 4a. A generic modeled format status or
   a single prose ending is NO_TOOLCALL_END in the guard; the
   real RepeatedFormatError value is FORMAT_ERROR_END. The
   distinction matters because 4b means the harness gave up
   after repeats, which points at format tolerance, the chat
   template, or the tool-call format, while 4a can be a single
   bad turn. Which of those causes any real run is UNVERIFIED
   until a trajectory is quoted.
4. Keep it distinct from overflow. A run can burn steps on
   format errors and also fill its window; if the exit status
   says RepeatedFormatError, that's the ending that fired, and
   overflow is at most a secondary cause argued from the
   trajectory, not assumed.

Scoring meaning: same rule as 1b. If the patch is non-empty, it
can still be scored, and a pass counts as a pass with the
FORMAT_ERROR_END class shown beside it. If the patch is empty,
there's nothing to score and the run can't pass. Reporting it
separately is what keeps two different fixes from being
confused: raising format tolerance or fixing the tool-call
format targets 4b, while a bigger window or shorter
observations targets section 1. A batch summary that merges 4b
into HAS_PATCH or NO_TOOLCALL_END can't tell whether a
format-related change helped, and one that merges it into a
generic failure count can't tell whether the model produced
scoreable work before the ending. The patch also predates the
format collapse by construction, since the ending steps
produced no executed action, so it may not reflect what the
agent would have submitted. That's a reading caution, labeled
UNVERIFIED for any specific run, not a reason to refuse
scoring.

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

### 7a. NEW: Missing trajectory (MISSING)

A task was expected, from a receipt, a patch file, or the batch
plan, but no trajectory file exists for it. Doc33 reports one
trajectory file missing entirely, and the old guard called it
ERROR. The guard now calls it MISSING, and a batch summary
keeps the row instead of dropping the task.

Detection: the task is known from some other artifact and the
trajectory file isn't there. That's all it takes, and it's also
all it says. Why the file is missing, whether the run happened,
and how it ended are unknown, insufficient evidence, until
some other record says. Don't guess a cause to fill the table,
and don't merge it into ERROR, because ERROR means a trajectory
was read and its ending wasn't recognized, which is a different
problem with a different fix.

Scoring meaning: MISSING isn't a model failure and doesn't
count as one, but it stays in the denominator and gets
reported, like the rest of section 7. If a patch file exists
for the task, the patch can still be scored on its own merits,
with MISSING beside the result, since the patch is what
scoring sees; the run's cause stays unknown either way. If no
patch exists either, there's nothing to score. A batch with
MISSING rows has a logging or filing problem to fix before its
pass count means much, same as section 8.

Note the asymmetry, because it's deliberate: a missing
trajectory is MISSING, but a present trajectory with a missing
patch file is an input ERROR in the guard, not MISSING. In the
first case the ending itself is unknown. In the second the
ending is known and the artifact scoring needs can't be
checked. Conflating them would hide which artifact to go fix.

## 8. Unknown, insufficient evidence

The trajectory, patch, or scoring record needed to bucket the run
doesn't exist or doesn't say. Signals: missing files, truncated
logs, a score with no trajectory, signals pointing two ways. This
category is a finding, not a shrug. A batch with many unknowns has
a logging problem to fix before its pass count means much. Note
that 2a without a trajectory belongs here, not in 2a, because the
clean submit and the passing visible tests are exactly what the
trajectory would have to show. CHANGED: a missing trajectory now
has its own guard class, MISSING (section 7a), but its taxonomy
home is still here and in section 7: unknown cause, counted,
not a model failure.

## Guard class to taxonomy bucket

- HAS_PATCH: not a failure by itself. Score it; a fail is
  section 3, a pass with a flag is flagged beside the pass.
- CLEAN_SUBMIT_EMPTY: section 2, usually 2a until proven
  otherwise.
- OVERFLOW_EMPTY: section 1a.
- OVERFLOW_WITH_PATCH: section 1b, plus section 3 if the patch
  fails scoring.
- FORMAT_ERROR_END: section 4b, plus section 3 if a patch
  exists and fails scoring.
- NO_TOOLCALL_END: section 4a.
- MISSING: sections 7a and 8.
- ERROR: section 8 until somebody reads the trajectory and
  argues a bucket from evidence.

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

- OPENED: doc33.md, for the real exit_status values
  ("Submitted", "ContextWindowExceededError",
  "RepeatedFormatError"), the overflow-with-patch and
  format-error-with-patch shapes, and the missing trajectory
  case, all treated as reported and UNVERIFIED beyond doc33's
  own wording.
- OPENED: ~/workspace/night-queue9/out/FAILURE_TAXONOMY_v2.md,
  the v2 taxonomy this updates, including its doc 31 reports.
- OPENED: ~/workspace/night-queue9/out/empty_patch_guard.py,
  for the v1 classes this taxonomy now maps from.
- NOT OPENED: any real trajectory, ROUND_20_KAGGLE_V2_V3.md,
  and the queue 10 verification jobs on the format-error limit
  and the submit flow. No run has been bucketed with v3 yet.
  That's UNTESTED.
