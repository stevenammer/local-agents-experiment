# Overclaim audit 2: docs 25 to 31 (queue 9, job 17)

Scope: I read docs 25, 26, 27, 28, 29, 30, and 31 in full, plus the
queue 8 overclaim audit. ROUND_20_KAGGLE_V2_V3.md is NOT OPENED. It
isn't in the local files I was given, and I can't check its sentences,
its numbers, or even that it says what doc 31 says it says. Anything
below that rests on it is UNVERIFIED. A sentence is flagged when it
claims more than the evidence in these docs supports. It may still be
true. It just isn't shown here.

Doc 31's own summary isn't treated as verified fact anywhere below.
It's a report about batches whose records I haven't opened.

## Doc 31, the new material

1. "No network commands in any trajectory." Which trajectories, how
many, and checked how? A scanner that matches known command shapes
can't support "any" without its limits stated, and obfuscated or
indirect egress wouldn't match. Rewrite: "No network commands were
found in the trajectories checked so far, using the scanner's known
patterns. That's UNVERIFIED for shapes the scanner doesn't match."

2. "Two runs ended in a clean submit with an EMPTY patch: the task
text names failing tests that aren't in the working tree, so the
agent runs the visible tests, sees them pass, and calls the code
correct." The first half is an observation. The second half is a
motive story. The trajectory can show commands and outputs, but
"calls the code correct" is an inference about why it stopped, and
other causes, like a filing bug, haven't been ruled out in this doc.
Rewrite: "Two runs ended in a clean submit with an EMPTY patch. One
candidate cause is that the failing tests named in the task text
aren't in the working tree, so the visible tests pass. That cause is
UNVERIFIED until the trajectories are quoted."

3. "Context overflow is the main failure (3 of 6 and 5 of 6)." Two
small batches, and the counts don't say whether overflow was the
primary cause or just present, or whether other failures overlapped
in the same runs. "Main" needs the full bucket counts. Rewrite:
"Context overflow showed up in 3 of 6 runs in one batch and 5 of 6
in another, as reported. Whether it's the main failure needs the
other causes counted the same way."

4. "One run ended with "action was not executed" after the agent
wrote a prose summary with no tool call." One run is an anecdote,
and the doc doesn't say whether that's the harness's exact wording
or a paraphrase, or which exit status came with it. Rewrite: "One
run reportedly ended after a prose summary with no tool call, with
an "action was not executed" message. Exact wording and exit status
are UNVERIFIED here."

5. "Queue 8 merged: 86 tests OK." Passing tests show the tools pass
their own tests. They don't show the tools are right on real inputs,
and no run log is quoted. Rewrite: "Queue 8 merged; its 86 tests
passed when run on merge. That doesn't show the tools are correct
on real trajectories."

6. "public summary is ROUND_20_KAGGLE_V2_V3.md in the repo; read it"
This asserts the file exists in the repo and is the public summary.
From here that's NOT OPENED and UNVERIFIED, and a reader without
repo access can't follow the instruction. Rewrite: "A public
summary is said to be ROUND_20_KAGGLE_V2_V3.md in the repo. It
wasn't opened for this audit, so its contents are UNVERIFIED here."

7. The title claim, "Round 20 merged (GitHub 5b6fa9c)", states a
merge and a commit. Nothing local lets me check either. That's fine
as a status note, but it shouldn't be quoted downstream as checked.
Rewrite: "Round 20 is reported merged, at the commit named in the
title. UNVERIFIED from local files."

## Docs 25 to 30, still standing

The queue 8 audit flagged 30 sentences in docs 25 to 30 and the one
page status. I re-read those docs and the flags still stand. The
ones that matter most, because later docs lean on them:

8. Doc 25: "Muse verified mini-swe-agent defaults:
environment.timeout 30 s, step_limit 0 (never fires), cost_limit
inert on a local model." No version or source, and "never fires" is
universal. Rewrite: "Muse reported these defaults for the version
it checked; source and version are UNVERIFIED here."

9. Doc 26: "14 sealed tasks unopened until after screening." A
process promise stated as fact, with no seal mechanism named.
Rewrite: "The 14 sealed tasks are meant to stay unopened until
after screening; the seal is procedural unless a mechanism is
named."

10. Doc 26: "No paid spend, no private code or data off the
laptop, no deleting models, no deploys." The same doc sends task code to free lanes, so the second
half overclaims. Rewrite: "No paid spend. Screening task code goes
to the free lanes; hidden tests and sealed tasks don't."

11. Doc 26: "They can show "tokens halved, pass rate not clearly
worse" but not a pass-rate difference." Even the weaker claim needs
the token metric defined and the counts paired. Rewrite: "At 14
tasks they may show a large token difference with pass counts close
together. They can't show a pass rate difference, and "can't tell"
is a valid result."

12. Doc 28: "55 tests OK across six new tools (trajectory analyzer,
run comparison, receipt check, patch check, batch summary, token
counter) plus 14 notes." Same problem as item 5, and doc 29 repeats
it with "Queue 6 merged: 84 tests OK." Rewrite both as tests passed
on merge, not tools proven.

13. Doc 29: "The real mini.yaml templates are now in hand, so the
F-arm configs can be built for real." Real templates don't make the
configs built from them correct or tested. Rewrite: "The real
mini.yaml templates are now in hand, so F-arm configs can be built
from real text. They stay UNTESTED until run."

14. Doc 29, job 2 premise: "(calls and elapsed seconds only; no token
variable exists)" A universal negative that doc 30 job 1 then
asks to verify, so it wasn't verified when written. Rewrite:
"calls and elapsed seconds only; whether a token variable exists
is UNVERIFIED."

15. Doc 30, job 9 premise: "the exact procedure that keeps the 14
sealed tasks from reaching any lane, any Muse doc or any public
file before screening ends" A procedure can't guarantee that
outcome. Rewrite: "the procedure meant to keep the 14 sealed tasks
out of every lane and public file, and what it can't guarantee."

## What didn't get flagged

Counts that name their denominator and stay narrow don't overclaim.
Neither do hedged lines that admit what's unknown. The pattern to
fix is the same as last time: universal words like never, any,
only, and none, motive stories told as observations, and reported
batch results quoted later as if they'd been checked.
