# Final report: sealed run

Status: template only. Every result field is TBD until it's filled from the sealed run's own records. Don't fill any field from memory, from a summary, or from an earlier run.

## How to fill this in

- Copy each number from its named source record, and write that source next to it.
- If a source record doesn't exist or can't be read, leave the field as TBD and log it in the deviations log. Don't estimate it.
- Don't change a definition, a threshold, or a conclusion wording after you've seen the results. If a definition wasn't fixed before unsealing, say so in the deviations log and use the can't tell wording if the missing definition affects the verdict.
- The conclusion is chosen by the decision table in section 9. The author's job is to look up the row, not to pick the wording that reads best.

## 1. What was run

| Item | Value |
|---|---|
| Run identifier | TBD |
| Date and time started | TBD |
| Date and time finished | TBD |
| Preregistration document and version | TBD |
| Preregistration hash | TBD |
| Amendment documents and hashes, if any | TBD |
| Task set identifier | TBD |
| Task set hash | TBD |
| Number of tasks | 14 |
| Arm A definition | TBD |
| Arm A model and version | TBD |
| Arm A config file | TBD |
| Arm A config hash | TBD |
| Arm K definition | TBD |
| Arm K model and version | TBD |
| Arm K config file | TBD |
| Arm K config hash | TBD |
| Harness name and version | TBD |
| Harness config hash | TBD |
| Prompt or template hashes | TBD |
| Scoring script and version | TBD |
| Scoring script hash | TBD |
| Token counting method and version | TBD |
| Random seeds, if any | TBD |
| Hardware used | TBD |
| Who ran it | TBD |
| Who scored it | TBD |
| Source records for this section | TBD |

Hash check: every hash above matches the sealed record, yes or no: TBD. If it's no for any item, name the item here and log it in section 8: TBD.

## 2. Primary table

Definitions, fixed before unsealing:

- A pass is TBD (copy the preregistered definition word for word, and name its source).
- An accepted change is TBD (copy the preregistered definition word for word, and name its source).
- Tokens per accepted change means total tokens counted under section 1's method, divided by accepted changes. If an arm has zero accepted changes, this value is undefined. Write "undefined" and don't write zero.
- Ratio vs A means that arm's tokens per accepted change divided by arm A's tokens per accepted change. Arm A's ratio is 1.00 by definition. If either value is undefined, the ratio is undefined.

| Arm | Passes of 14 | Accepted changes | Total tokens | Tokens per accepted change | Ratio vs A |
|---|---|---|---|---|---|
| A | TBD of 14 | TBD | TBD | TBD | 1.00 |
| K | TBD of 14 | TBD | TBD | TBD | TBD |
| TBD, if a further arm was preregistered | TBD of 14 | TBD | TBD | TBD | TBD |

Win rule criteria, copied from the preregistration (source: TBD):

- Pass criterion: arm K passes no fewer than arm A minus 2. Arm A passes: TBD. Arm K passes: TBD. Criterion met, yes or no: TBD.
- Token criterion: arm K's tokens per accepted change are at most half of arm A's. Arm A: TBD. Arm K: TBD. Half of arm A: TBD. Criterion met, yes or no: TBD.

If either criterion can't be evaluated because a number above is missing or undefined, write "can't be evaluated" instead of yes or no. That triggers the can't tell outcome in section 5.

## 3. Paired outcome table

One row per task. Don't drop a task from this table for any reason. If a task wasn't scored in an arm, write TBD in that cell and log why in section 8.

| Task | Repo | Arm A pass or fail | Arm K pass or fail | Arm A tokens | Arm K tokens |
|---|---|---|---|---|---|
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD | TBD |

Summary of the pairs:

| Outcome | Count |
|---|---|
| Both arms pass | TBD |
| Arm A passes, arm K fails | TBD |
| Arm K passes, arm A fails | TBD |
| Both arms fail | TBD |
| Not scored in one or both arms | TBD |
| Total | TBD, and it must equal 14 |

Check: the counts above add up to 14, yes or no: TBD. Arm A's passes here match section 2, yes or no: TBD. Arm K's passes here match section 2, yes or no: TBD.

## 4. Discordant pairs and the exact p-value

A discordant pair is a task where one arm passes and the other fails. Pairs where both arms agree don't enter the sign test.

- Pairs where arm K passes and arm A fails, called b: TBD.
- Pairs where arm A passes and arm K fails, called c: TBD.
- Discordant pairs, n = b + c: TBD.
- Concordant pairs: TBD.
- Exact one-sided sign-test p-value, in arm K's favour: TBD.
- How it was computed, script name and version: TBD.
- Preregistered significance threshold, if one was fixed before unsealing: TBD. If none was fixed, write "none was fixed" and don't apply one now.

The p-value is the probability, if the two arms were equally likely to win each discordant pair, of arm K winning at least b of the n discordant pairs:

p = sum over i from b to n of C(n, i) times (1/2) to the power n.

If n is 0, there are no discordant pairs, the test says nothing, and p is reported as 1 by convention. Write that out in words if it happens, don't just print the number.

### The floor on the p-value

The smallest p-value this test can ever produce is set by n, not by how well arm K did. It's reached when arm K wins every discordant pair, so b = n, and then only one term survives in the sum:

p floor = (1/2) to the power n.

There are 14 tasks, so n can't be more than 14, and the absolute floor for this run is:

(1/2) to the power 14 = 1 / 16384 = 0.0000610, to four significant figures.

That's a floor, not a result. The actual floor for this run depends on the actual n, which is TBD above, so report it as (1/2) to the power TBD = TBD once n is known. For reference, computed from the same formula: n = 5 gives 1/32 = 0.03125, n = 6 gives 1/64 = 0.015625, n = 8 gives 1/256 = 0.00390625, and n = 10 gives 1/1024 = 0.0009765625. So if only a handful of pairs are discordant, even a clean sweep can't produce a small p-value, and the report shouldn't pretend otherwise.

Don't report a p-value smaller than the floor for the observed n. If the computed value is smaller, the computation is wrong, and that's a deviation to log in section 8.

## 5. The can't tell outcome

Can't tell is a first-class result. It isn't a failed win, it isn't a soft no win, and it isn't a wording to reach for when the numbers are disappointing. It's the correct verdict when the run, as it actually happened, can't answer the question it was sealed to answer. Reporting it plainly is a success of the design, because the alternative is dressing up missing or broken evidence as a finding.

Can't tell is triggered if any one of these conditions holds. Check each one and write yes or no:

| Trigger condition | Holds? |
|---|---|
| Fewer than 14 tasks have a scored pass or fail in both arms | TBD |
| Either arm has zero accepted changes, so tokens per accepted change or the ratio vs A is undefined | TBD |
| Token counts are missing, incomplete, or weren't counted the same way in both arms | TBD |
| A config hash, task set hash, or scoring script hash doesn't match the sealed record | TBD |
| The pass definition or the accepted change definition wasn't fixed before unsealing, and the choice changes the verdict | TBD |
| A contamination or instrument problem in section 7 affects enough tasks to change either win rule criterion, judged by the rule fixed before unsealing: TBD | TBD |
| A deviation in section 8 breaks a preregistered rule that the verdict depends on | TBD |
| The preregistered discordant pair minimum, if one was fixed before unsealing, wasn't reached. Minimum: TBD. Observed n: TBD | TBD |

If no discordant pair minimum was fixed before unsealing, don't invent one afterwards. A small n limits what the p-value can show, and section 4 already says so, but it doesn't by itself turn a win or a no win into can't tell unless the preregistration said it would.

If any row above is yes, the verdict is can't tell, whatever the primary table says. Name the triggering rows here: TBD. Then state what would have to change for a rerun to be able to tell, without claiming the rerun would come out either way: TBD.

## 6. Secondary metrics

These don't decide the verdict. Report them because they're part of the cost of the result, and don't use them to upgrade or downgrade the conclusion.

| Metric | Arm A | Arm K | How it was measured |
|---|---|---|---|
| Wall time, total | TBD | TBD | TBD |
| Wall time per task, median | TBD | TBD | TBD |
| GPU minutes, total | TBD | TBD | TBD |
| GPU minutes per accepted change | TBD | TBD | TBD |
| Sessions, count | TBD | TBD | TBD |
| Sessions that ended in an error, count | TBD | TBD | TBD |
| Owner's minutes, total | TBD | TBD | TBD |
| Owner's minutes spent setting up | TBD | TBD | TBD |
| Owner's minutes spent supervising or intervening | TBD | TBD | TBD |
| Owner's minutes spent scoring or reviewing | TBD | TBD | TBD |
| Owner interventions during runs, count | TBD | TBD | TBD |

If a metric wasn't recorded, write TBD and say it wasn't recorded. Don't reconstruct it from timestamps unless the preregistration said that's how it's measured.

## 7. Repo split

Show each repo separately. Don't pool them into the headline numbers without also showing this split, because 14 tasks across three repos means one repo can carry or sink the whole result.

| Repo | Tasks | Arm A passes | Arm K passes | Arm A tokens per accepted change | Arm K tokens per accepted change | Ratio vs A |
|---|---|---|---|---|---|---|
| oss-sss | TBD | TBD | TBD | TBD | TBD | TBD |
| interview-coach | TBD | TBD | TBD | TBD | TBD | TBD |
| effort-demo | TBD | TBD | TBD | TBD | TBD | TBD |
| Total | TBD, and it must equal 14 | TBD | TBD | TBD | TBD | TBD |

Check: the task counts add up to 14, yes or no: TBD. The pass counts match section 2, yes or no: TBD.

Plain reading of the split, limited to what the table shows: TBD. If a repo has so few tasks that its row can't support a claim on its own, say that instead of making the claim.

## 8. Contamination and instrument caveats, and deviations log

### Contamination caveats

Answer each one from records, not from confidence. TBD means it wasn't checked, and the report should say it wasn't checked.

- Could either model have seen these tasks, their solutions, or the repos' later history in training? What's known, and what's not known: TBD.
- Was any task, solution, or later commit reachable from inside the run environment, through the file system, git history, or the network? What was checked, and how: TBD.
- Were the task prompts written from information that only exists after the fix, such as the fixing commit or its message? How that was prevented or checked: TBD.
- Did either arm get information the other didn't, including hints, retries, or owner help? TBD.
- Anything else that could let an arm retrieve an answer instead of deriving one: TBD.

### Instrument caveats

- Does the scoring test actually test the task, and could a correct change fail it or a wrong change pass it? Known cases: TBD.
- Are token counts complete for both arms, including cached tokens, retries, and subagent calls? What's included and what's excluded: TBD.
- Did the harness, the meter, or the serving stack fail, truncate, or time out on any task? Which tasks: TBD.
- Were limits such as step caps, cost caps, or timeouts hit, and did they bind one arm harder than the other? TBD.
- How many runs were repeated or discarded, and under what rule: TBD.

### Deviations log

One row per deviation from the preregistration, including deviations that helped and deviations that hurt. If there were none, write "none" and name who checked.

| Date | What deviated | Preregistered rule it touches | Which tasks or arms it affects | Effect on the verdict, and how that was judged |
|---|---|---|---|---|
| TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD |
| TBD | TBD | TBD | TBD | TBD |

## 9. Conclusion

The wording is chosen by this table, using section 2's criteria and section 5's triggers. Work down the rows and stop at the first row that applies.

| Row | Condition | Wording to use |
|---|---|---|
| 1 | Any can't tell trigger in section 5 holds | Can't tell |
| 2 | No trigger holds, and both win rule criteria in section 2 are met | Win |
| 3 | No trigger holds, and at least one win rule criterion in section 2 isn't met | No win |

Row that applies: TBD. Numbers that put it in that row: TBD.

Then write one plain-English paragraph, using exactly one of the three wordings below, with the TBDs replaced by the reported numbers and nothing else changed in substance. Don't add a fourth wording, don't blend two of them, and don't soften the chosen one with a qualifier that reverses it.

Win wording: "Arm K met the rule we set before the run. It passed TBD of 14 tasks against arm A's TBD of 14, which is within the two-task margin we allowed, and it used TBD tokens per accepted change against arm A's TBD, which is at most half. On the terms we sealed in advance, that's a win. It doesn't show that arm K is better in general, only that it met this rule on these 14 tasks."

No win wording: "Arm K didn't meet the rule we set before the run. It passed TBD of 14 tasks against arm A's TBD of 14, and it used TBD tokens per accepted change against arm A's TBD, so the criterion that failed was TBD. On the terms we sealed in advance, that's not a win, and we aren't moving the rule after seeing the numbers."

Can't tell wording: "We can't tell from this run whether arm K meets the rule we set. The numbers we have are TBD of 14 passes for arm K and TBD of 14 for arm A, with TBD and TBD tokens per accepted change, but TBD stopped the run from answering the question. That's a result about the run, not about arm K, and it would take a rerun with TBD fixed to get an answer either way."

Chosen paragraph, copied from above with numbers filled in: TBD.
