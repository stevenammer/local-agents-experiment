# Token accounting

This is a definition note, not a measurement. I haven't opened an external source for it, so there's nothing to mark OPENED. The arm names and the vault language come from doc 27 and doc 26, which I read locally. Any claim about how a vendor counts or bills tokens internally is UNVERIFIED here: this file defines what you'll count, not what a vendor counts.

## The metric

"Subscription tokens per accepted change" means: total subscription (frontier model) tokens charged to an arm, divided by the number of vault passes in that arm. Doc 26 says results are "vault pass", never "accepted" in the loose sense, so if you keep the shorter name, define it every time so nobody reads it as merged, shipped, or human approved.

- Always report numerator, denominator, and quotient together. A quotient alone hides a tiny denominator.
- If the denominator is zero, the metric is undefined, not zero and not infinite. Report tokens spent and zero passes.
- The task set is fixed before the run. Tasks started count even if they fail, time out, or produce an empty patch.

## The three arms

- **Frontier only.** The frontier model plans, writes code, reviews, and fixes. Every frontier token in that loop counts: prompt, completion, and reasoning tokens if the provider reports them, including failed attempts, retries, review passes, and tokens spent on tasks that never pass.
- **Frontier plus free lane.** The frontier model plans and reviews, the free lane (local model on Kaggle or Colab, per doc 26) does the repo work. Frontier tokens count exactly as above. Free lane tokens don't enter the subscription numerator, but they must be reported beside it, or the "saving" is just hidden work.
- **Free lane only.** No frontier tokens anywhere in the task loop. The numerator is zero only if no frontier token touched planning, prompt writing for that task, review, retry choice, or patch selection. If a frontier model picks which patch gets scored, it isn't free lane only anymore, whatever the spreadsheet says.

## What counts, what doesn't

Counts in the subscription numerator:

- Every frontier call charged to the arm, including system prompts you send, tool results and file contents you paste back, and context you resend on each turn. Repeated context is real consumption, so it counts every time it's sent.
- Frontier tokens spent diagnosing a failure and choosing a retry, if that diagnosis is part of the arm. You can't move diagnosis off the books and call it zero.
- Tokens on tasks that fail. Excluding them would reward an arm for giving up early.

Doesn't count in the numerator, but gets its own column:

- Local model tokens, Kaggle or Colab GPU time, and laptop scoring time. They're real costs, they just aren't subscription tokens.
- Human time. Report it separately if you report it at all, and don't convert it into tokens with an invented exchange rate.

Doesn't count at all:

- Tokens from unrelated work.
- One-time setup that isn't charged to a task, provided it's shared across arms and you say so. If setup was built for one arm only, charge it to that arm or disclose it; don't quietly assign it to nobody.

## Cache reads

- Fix the rule before the run, not after you've seen which rule makes your preferred arm look better.
- Recommended default: count cache read tokens in the numerator at their reported token count, because the model still saw that context, and also report a second total that excludes cache reads. Report both, every time, so the choice can't be shopped per result.
- If the provider doesn't report cache reads, say cache reads are UNVERIFIED and don't claim a caching saving. Whether any given provider reports them, and in what field, is UNVERIFIED here.

## Local model tokens

- Never add them to subscription tokens, and never drop them either.
- Report free lane prompt and completion tokens per task, plus steps and wall time, so a reader can tell whether a subscription saving came from efficiency or from brute force retries.
- If the local stack doesn't report token usage, say so and report steps and wall time instead. Don't estimate local tokens from chars and present the estimate as a count; if you estimate, label the chars per token assumption the way the context budget table does.

## The three easiest ways to game it

1. **Shrink the work, not the tokens.** Score only easy tasks, drop failed tasks from the report, or quietly redefine "accepted" as "patch produced". Guard: fixed task set named in advance, pass count over all tasks started, vault pass as the only denominator.
2. **Move frontier work off the books.** Use the frontier model to plan, debug, write the prompt, or select the winning patch, then label the arm free lane only. Guard: a per-arm call log, and a rule that any frontier touch reclassifies the task into the frontier plus free lane arm.
3. **Hide retries and cache.** Retry until a pass appears and count only the winning run, or exclude cache reads after seeing the totals. Guard: count every attempt charged to the arm, cap retries in advance, and freeze the cache rule before the first run.

A softer fourth risk, worth naming: comparing arms on different task sets, different step limits, or different retry caps and presenting the quotients as comparable. They aren't, unless those settings match or the differences are disclosed beside the numbers.
