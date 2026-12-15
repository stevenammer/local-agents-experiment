# Context budget table

Short answer: with a 65,536 token window and a 3,000 token starting
prompt, you've got 62,536 tokens left for history growth. At an assumed
4 chars per token, average observations of 1k, 2k, 4k, and 8k chars
allow at most 250, 125, 62, and 31 observations. Those are ceilings,
not predictions, because assistant replies and formatting also eat
space and I haven't counted them in the main table.

## Inputs: given, assumed, and unverified

- Window: 65,536 tokens. That's given in the job spec (doc 25). I
  haven't measured the serving setup, so it's given, not verified by me.
- Starting prompt: 3,000 tokens, also given in the job spec. I'm
  treating it as system plus task text already in the window before
  the first observation. If the real prompt is bigger, every row shrinks.
- Average observation sizes: 1,000, 2,000, 4,000, and 8,000 chars, as
  specified. Note the unit mismatch: observations are in chars and the
  window is in tokens, so a conversion is unavoidable.
- **Assumption, stated explicitly: 4 chars per token.** That's a rule
  of thumb I'm assuming, not a measurement of this model or tokenizer.
  Code, JSON escaping, digits, and paths don't tokenize like plain
  English, so the real ratio for these runs is UNVERIFIED until
  somebody measures it from a real trajectory. The sensitivity table
  below shows how much the answer moves if the ratio is off.
- One step adds one observation and old observations stay in history.
  Whether one model call can add more than one observation in this
  setup is UNVERIFIED here (the queue 2 meter howto flags the same
  edge case).

## Arithmetic

```text
tokens left after prompt = 65,536 - 3,000 = 62,536
tokens per observation   = observation chars / chars per token
steps that fit           = floor(62,536 / tokens per observation)
```

Floor, because a partial observation doesn't fit.

| Avg observation | Tokens each at 4 chars/token | Division | Steps that fit | Check |
| --- | --- | --- | --- | --- |
| 1,000 chars | 1,000 / 4 = 250 | 62,536 / 250 = 250.144 | 250 | 250 x 250 = 62,500, 36 left |
| 2,000 chars | 2,000 / 4 = 500 | 62,536 / 500 = 125.072 | 125 | 125 x 500 = 62,500, 36 left |
| 4,000 chars | 4,000 / 4 = 1,000 | 62,536 / 1,000 = 62.536 | 62 | 62 x 1,000 = 62,000, 536 left |
| 8,000 chars | 8,000 / 4 = 2,000 | 62,536 / 2,000 = 31.268 | 31 | 31 x 2,000 = 62,000, 536 left |

## Sensitivity to the chars per token assumption

Same arithmetic, only the assumed ratio changes. Read across a row to
see how wrong the main table could be.

| Assumed chars/token | 1k chars | 2k chars | 4k chars | 8k chars |
| --- | --- | --- | --- | --- |
| 3.0 | 187 | 93 | 46 | 23 |
| 3.5 | 218 | 109 | 54 | 27 |
| 4.0 (main table) | 250 | 125 | 62 | 31 |
| 4.5 | 281 | 140 | 70 | 35 |

Example check for the 3.0 row, 4k column: 4,000 / 3 = 1,333.33 tokens
per observation, and 62,536 / 1,333.33 = 46.902, so 46 steps. The
spread is wide: at 4k chars the answer is somewhere from 46 to 70
steps across this ratio range, so don't quote 62 without the assumption
attached.

## Sensitivity to assistant reply size

The main table gives each assistant reply zero tokens, which isn't
real. If the average reply is A tokens, the honest formula is
`floor(62,536 / (observation tokens + A))`. I don't have a measured A,
so the A values below are illustrative hypotheticals, not data.

| Hypothetical A (tokens/reply) | 1k chars | 2k chars | 4k chars | 8k chars |
| --- | --- | --- | --- | --- |
| 0 (main table) | 250 | 125 | 62 | 31 |
| 150 | 156 | 96 | 54 | 29 |
| 300 | 113 | 78 | 48 | 27 |
| 600 | 73 | 56 | 39 | 24 |

Example check: at 4k chars and A = 300, each step costs
1,000 + 300 = 1,300 tokens, and 62,536 / 1,300 = 48.105, so 48 steps.
Small observations are hurt most by reply size, because the reply is
then the bigger half of each step.

## Other reasons these are ceilings

- Formatting overhead isn't counted: the JSON wrapper, the meter line,
  and role markers take tokens, and whether the chars figure already
  includes them depends on how it was measured. UNVERIFIED here.
- No output room is reserved. If the 65,536 window must also hold the
  next reply, the usable history budget is smaller than 62,536. How
  the server splits that is NOT OPENED in this job.
- Averages hide spikes. One huge observation can overflow a run whose
  average looks safe. This table answers "how many average steps fit",
  not "will this run survive".

## Reading it against the 60 step limit

Queue 4 job 5 sets step_limit 60. Against the main table:

- At 4k chars average, 60 observations cost 60 x 1,000 = 60,000 tokens,
  plus the 3,000 token prompt is 63,000, leaving
  65,536 - 63,000 = 2,536 tokens for all 60 replies and overhead
  combined. That's about 42 tokens per reply, so overflow before
  step 60 is likely unless replies are tiny. "Likely" is my inference
  from the arithmetic, not a measured result.
- At 8k chars average, the window fills near step 31, so the step
  limit doesn't prevent overflow there. It only caps runs that don't
  overflow.
- At 1k or 2k chars average, the step limit fires first by a wide
  margin, and overflow isn't the binding constraint.

If observations get truncated at 4,000 chars (doc 25 mentions testing
10,000 down to 4,000), the 4k row becomes a per observation worst case
instead of an average, assuming the cap covers the whole observation
and not just the output body. Whether it does is UNVERIFIED here.

## What would make this real

Measure, from a saved trajectory, the real starting prompt in tokens,
the real chars per token ratio for observations, and the average reply
size A. Until then, every number here rests on the labeled 4 chars per
token assumption and the given 3,000 token prompt, and I'd treat the
step counts as ceilings.
