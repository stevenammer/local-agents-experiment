# Overclaim audit: docs 25 to 30 and ONE_PAGE_STATUS.md (queue 8, job 12)

Scope note: I read docs 25, 26, 27, 28, 29 and 30 in full, plus ONE_PAGE_STATUS.md. Most of docs 27 to 30 are job instructions, not claims, so I only flag their factual premises. A claim is listed when the sentence says more than the evidence in these documents supports. It may still be true. It just isn't shown here.

## Doc 25

1. "Muse verified mini-swe-agent defaults: environment.timeout 30 s, step_limit 0 (never fires), cost_limit inert on a local model." No version, source or date is given, and "never fires" and "inert" are universal claims about behaviour that depends on version and config. Rewrite: "Muse reported these defaults for the version it checked (source and version UNVERIFIED here); confirm against the installed version before relying on them."
2. "Local-Splitter paper: we fully do none of its 7 tactics, partly 4." The tactics aren't named and "partly" isn't defined, so the count can't be checked from this doc. Rewrite: "Against the paper's 7 tactics, our own scoring was 0 fully done and 4 partly done; the tactic by tactic scoring is in the linked note."

## Doc 26

3. "Hidden vault decides pass or fail; the gate was checked with empty and stub-body patches (both fail on 2 tasks)." The first clause sounds general. The check covered 2 of the screening tasks and 2 cheat shapes. Rewrite: "The vault decides pass or fail. So far it has rejected empty and stub-body patches on 2 tasks; the other tasks and cheat shapes are untried."
4. "They can show 'tokens halved, pass rate not clearly worse' but not a pass-rate difference." Even the weaker claim needs the token metric defined and the pass counts paired, neither of which this doc shows. Rewrite: "At 14 tasks they may show a large token difference with pass counts close together; they can't show a pass-rate difference, and 'can't tell' is a valid result."
5. "14 sealed tasks unopened until after screening." That's a process promise stated as a fact, with no access log or seal mechanism named. Rewrite: "The 14 sealed tasks are meant to stay unopened until after screening; the seal is procedural, not technical, unless a mechanism is named."
6. "No paid spend, no private code or data off the laptop." The same doc says free lanes run tasks on Kaggle and Colab, and ONE_PAGE_STATUS.md says most tasks come from the owner's own projects, so task code does leave the laptop. Rewrite: "No paid spend. Screening task code goes to the free lanes; hidden tests and sealed tasks don't."
7. "Colab free-tier remote-access bans lift only with a paid plan AND a positive compute balance." No source is cited for an "only" claim about a third party's policy. Rewrite: "In our case the ban didn't lift on the free tier; whether a paid plan plus a positive balance is the only route is UNVERIFIED."
8. "PREREG.md and PREREG_AMENDMENT_1.md are frozen." Frozen by what mechanism isn't stated, and an amendment existing shows the freeze has an exception path. Rewrite: "PREREG.md is treated as frozen, with changes only through numbered amendments."

## Doc 28

9. "55 tests OK across six new tools ... plus 14 notes." Passing tests show the tools pass their own tests, not that they're correct, and the count isn't tied to a run log here. Rewrite: "Six new tools arrived with 55 tests that passed when run on merge; that doesn't show the tools are correct on real inputs."
10. "Things to act on: worker internet access (risk 3)." Stated as settled, but no trajectory evidence is quoted in this doc. Rewrite: "Things to act on: check whether the worker can reach the internet (risk 3), and quote the trajectory evidence either way."

## Doc 29

11. "Queue 6 merged: 84 tests OK." Same problem as item 9. Rewrite: "Queue 6 merged; its 84 tests passed on merge."
12. "The real mini.yaml templates are now in hand, so the F-arm configs can be built for real." Having templates doesn't show the configs built from them are correct or tested. Rewrite: "The real mini.yaml templates are now in hand, so F-arm configs can be built from real text; they'll still be UNTESTED until run."
13. Job 2 premise: "calls and elapsed seconds only; no token variable exists." That's a universal negative about the template variables, and doc 30 job 1 then asks for it to be verified, so it wasn't verified yet. Rewrite: "calls and elapsed seconds only; whether a token variable exists is UNVERIFIED."

## Doc 30 premises

14. Job 3 assumes the Qwen3.6-35B-A3B card gives recommended sampling values for coding or thinking and non-thinking modes. That isn't shown until the card is opened. Rewrite: "Check whether the card recommends values for each mode; report blanks as blanks."
15. Job 11 premise: "what changes the reasoning-cap problem." The problem itself isn't defined or evidenced in these docs. Rewrite: "what, if anything, the docs say about reasoning length limits on CPU."
16. Job 9 asks for "the exact procedure that keeps the 14 sealed tasks from reaching any lane." A procedure can't guarantee that outcome, only reduce the risk. Rewrite: "the procedure meant to keep the 14 sealed tasks out of every lane, and what it can't guarantee."
17. Job 10 premise: a result on 6 screening tasks could "justify promoting an arm to the sealed run." Six tasks can justify a choice, not a conclusion. Rewrite: "what result would be enough to pick an arm for the sealed run, given that 6 tasks can't prove it's better."

## ONE_PAGE_STATUS.md

18. "the same allowance should stretch about twice as far." That's the hope, not a measured result, and no token accounting is shown. Rewrite: "the hope is that the same allowance stretches about twice as far; that hasn't been measured yet."
19. "The bar was set in writing before the runs started, so it can't be moved later." Writing doesn't prevent moving a bar, and doc 26 shows an amendment file exists. Rewrite: "The bar was set in writing before the runs started, so moving it later would be visible."
20. "each a real past fix turned back into a problem: tests fail before the fix, pass after it." Stated for all 20 tasks, with no per task check shown. Rewrite: "each is meant to be a real past fix turned back into a problem, with tests that fail before it and pass after it; that check isn't shown task by task here."
21. "The other 14 are sealed and will be scored once, at the end, with the setup frozen, so nobody can tune to the final exam." Future promises stated as facts, and "nobody can" is stronger than a procedural seal supports. Rewrite: "The other 14 are meant to stay sealed, be scored once at the end with the setup frozen, and not be tuned to; that's a discipline, not a lock."
22. "The model writing code never sees the hidden tests that judge it." The same page later says the free computers can reach the internet and the tasks come from public projects, so "never" isn't established. Rewrite: "The model isn't given the hidden tests; whether it could reach them or the original fix online is still open."
23. "an old score was measuring a broken setup, not a weak model." Both could be true. Crashes explain part of the score, not all of it. Rewrite: "an old score was partly measuring a broken setup; how much was the model is still unknown."
24. "passed 1 task on its first full try, using none of the paid allowance." Planning, scoring and diagnosis by the paid assistant aren't counted in that sentence. Rewrite: "passed 1 task on its first full try, with the coding itself using none of the paid allowance; planning and scoring still did."
25. "which looks like a filing bug in our own setup rather than the model giving up. That cause is still UNVERIFIED." The first half leans on a cause the second half admits is unverified. Rewrite: "two handed in empty changes; the cause is UNVERIFIED, with a filing bug in our setup as one candidate."
26. "Some savings are already real. Trimming the standing instructions cut session startup cost by about a third, and a tool that shrinks bulky machine-readable output cut one test session by about a third too." One test session isn't a general saving, and neither figure shows its denominator. Rewrite: "Two savings look real but narrow: trimming standing instructions cut measured startup cost by about a third, and an output shrinking tool cut one test session by about a third. Neither has been shown across many sessions."
27. "The hidden tests have rejected every deliberately useless change so far, empty and gutted code alike, 4 of 4." True only for the tried shapes on the tried tasks, which the next sentence partly admits. Rewrite: "The hidden tests rejected the deliberately useless changes tried so far, 4 of 4, covering empty and gutted code on 2 tasks. Other cheats are untried."
28. "two more free batches are running ... and the laptop model works overnight." Present tense status with no timestamp check, so it goes stale silently. Rewrite: "As of doc 24, two more free batches were running and the laptop model was set to work overnight; check current status before quoting this."
29. Risk 2: "Either hole would poison the results." Too absolute. A hole could inflate some passes without voiding every result. Rewrite: "Either hole could inflate passes and weaken what the results mean."
30. The Sources section says docs 21 and 22 are covered "only through their output logs," but earlier sentences don't mark which claims rest on that secondhand coverage. Rewrite: add "Claims resting on docs 21 and 22 are secondhand" at the top, not only in Sources.

## Not flagged

Counts that name their denominator and stay narrow, such as "2 of 6" and "passed 2 of 2 practice tasks," don't overclaim. Neither do the hedged lines, such as "we can't tell yet" and "may be the honest answer." The pattern to fix is universal words (never, every, only, can't, none) and future promises written in the present tense.
