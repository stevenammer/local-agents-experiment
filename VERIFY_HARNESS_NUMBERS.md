# Verify harness numbers: 63 of 413 vs 102 of 413

Date accessed: Dec 14, 2026.

## Source status, and the flag that matters

- OPENED, primary: https://arxiv.org/abs/2611.38385 , the arXiv abstract page for "What Compact MoE Models Reveal About Coding Harnesses" by Pawel Zarzycki, submitted Nov 28, 2026.
- NOT OPENED, primary: the arXiv PDF body. I tried the View PDF link on the abstract page twice and it landed on the arXiv search page both times, so I couldn't read Table 1 in the primary PDF in this job. I'm not claiming I did.
- OPENED, mirror: https://www.paperpeel.com/paper/2611.38385 , a full text mirror. The table, model, and cohort details below come from that mirror unless I say the abstract confirms them. Treat them as mirror-checked, not primary-checked, until someone opens the PDF and eyeballs Table 1.
- Prior context I read first: `~/workspace/night-queue3/out/HARNESS_EFFECTS_NOTES.md`. It had the same gap. It opened the abstract plus the same mirror, and it didn't open the arXiv PDF either. This job doesn't close that gap.

## What the primary abstract confirms on its own

- The paper evaluates four compact open-weight mixture-of-experts models, Qwen3-Coder-30B-A3B, Nemotron-Nano-3-30B, gpt-oss-20b, and Gemma-4-26B-A4B, on 413 SWE-bench-Live MultiLang issues.
- The five harnesses are Codex CLI, OpenCode, mini-SWE-agent, SWE-agent, and the DeepSeek harness.
- It describes all configurations as run, with a common-cohort check across three models and four harnesses.
- It doesn't print the 63 or the 102 in the abstract. The 63 in the abstract is a different number: shared successes between the DeepSeek harness and SWE-agent for Qwen on 411 jointly eligible issues. Don't confuse the two.

## What the mirror's Table 1 says

- Table: Table 1. Its caption, paraphrased, says retained successes out of 413 assigned benchmark issues per configuration, and warns that the full grid includes configurations collected under different cohorts and serving routes.
- Model row: Qwen, meaning Qwen3-Coder-30B-A3B.
- Cells: mini-SWE-agent 63, SWE-agent 102. Both are counts out of 413 assigned issues, so 63 of 413 and 102 of 413 is the right way to state them. My arithmetic puts those at 15.3 percent and 24.7 percent, a gap of 39 issues or 9.4 percentage points. The percentages are mine, not printed cells I read.
- The same row also shows Codex CLI 61, OpenCode 67, and DeepSeek harness 101, each out of 413. I'm including those so the pair isn't read in isolation.

## Are the cohorts the same for this pair?

- Yes for this specific pair, on the mirror's account, and this is the part people are most likely to get wrong in the other direction. The common-cohort block crosses Qwen3-Coder-30B-A3B, Nemotron-Nano-3-30B, and gpt-oss-20b with Codex CLI, OpenCode, mini-SWE-agent, and SWE-agent in one cohort and serving route, 4,956 assigned slots. Qwen under mini-SWE-agent and Qwen under SWE-agent both sit inside that block, so the 63 vs 102 contrast isn't a cross-cohort contrast.
- The cross-cohort parts of Table 1 are the DeepSeek harness column and the whole Gemma-4 row. Those runs span separate cohorts, serving routes, and grading budgets. So you can't give the Qwen DeepSeek cell, 101 of 413, the same clean reading, and you can't give any Gemma cell that reading either.
- One more denominator check from the mirror: the paired mini vs SWE comparison for Qwen uses 412 common eligible issues, not 413, with 18 mini-only and 57 SWE-only successes. That's a paired subset, so it won't reconcile exactly with the 63 and 102 assigned-issue counts, and it shouldn't be quoted as if it does.

## Verdict

- The figure checks out against the mirror's Table 1 and against the primary abstract's setup: Qwen3-Coder-30B-A3B, 63 of 413 under mini-SWE-agent, 102 of 413 under SWE-agent, same common-cohort block.
- It isn't fully primary-verified, because I couldn't open the primary PDF body. If this number is going anywhere load-bearing, open the PDF, confirm Table 1 and the common-cohort definition there, and then drop this flag.
