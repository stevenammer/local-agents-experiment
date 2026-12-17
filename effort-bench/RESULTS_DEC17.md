# E.F.F.O.R.T. bench, first numbers (Dec 17, 2026)

Question: which everyday E.F.F.O.R.T. jobs can plain code do with no model at all?
Four jobs: sort a note into a bucket, pull a task's due date, pick an alert level (now / batch / ignore), summarize an email in one line.

Code: `effort_bench.py` (scorer) and `rules_baseline.py` (plain rules, standard library only). Both written by Muse, reviewed and re-run by Claude. Answer keys are held back so they can stay usable as tests.

| Job | Original 20 items | Fresh 10 items |
|---|---|---|
| Bucket | 16/20 | 10/10 |
| Due date | 18/20 | 10/10 |
| Alert level | 17/20 | 10/10 |
| Summary (first sentence) | 0/20 | not tested |

Caveats:
- The fresh 10 were written by the same author as the rules, so 10/10 is likely too easy. A blind set from a different author is queued (Dots queue 05).
- Misses on the original set: vague dates ("end of the month", "in two weeks"), soft ideas, and junk alerts marked batch instead of ignore.
- Summary is where plain code fails outright. That's the first job a small local model should take.

## Blind test (Dec 17, afternoon)
Dots, a second free assistant, wrote 30 realistic notes and 10 realistic emails without seeing the rules or the earlier answer keys. Muse also fixed the two due-date misses before this test (now 20/20 on the original set, which isn't blind).

| Job | Self-written holdout | Blind set from Dots |
|---|---|---|
| Bucket | 10/10 | 2/10 |
| Due date | 10/10 | 7/10 |
| Alert level | 10/10 | 4/10 |
| Summary (rules, keyword points) | 9.58 of 20 on the original set | 2.25 of 10 |

What this means: plain rules looked great on tests their own author wrote and fell apart on realistic, messy notes. Bucket mostly defaulted to "task". That's the honest baseline a small local model has to beat.

Next: `model_io.py` (Muse queue 79, 31 tests passing) builds the prompt for each job and turns a small model's messy answer back into the scorer's format. It hasn't met a real model yet. The blind sets stay private until the model is scored on them, so they stay blind.

## Background research (Dots queue 04, other people's numbers, not ours)
- Public CPU-only tests on a low-power Intel N100 (Q4 quant, llama.cpp): Qwen3.5 2B about 8 tokens/s, Gemma 4 E2B about 7, Qwen3 4B about 4. Unverified by us.
- Keyestudio KS5017 robot car: the stock sketch serves its own control page on the car's Wi-Fi (one client at a time). The exact request it uses to drive wasn't found in the docs.
