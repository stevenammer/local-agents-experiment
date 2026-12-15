# Screening results, free GPU lane, batch 1 (exploratory, N=6, not a verdict)

Setup: Qwen3.6-35B-A3B (UD-Q4_K_M, 22.1 GB) on a Kaggle T4 pair via llama.cpp, mini-swe-agent, window 65,536 tokens, no Claude tokens used. Scoring: apply the patch to a clean tree at the task's parent commit and run the hidden tests ("vault pass", never "accepted").

Speed on this lane: prefill about 1,440 tokens/s, decode about 66 tokens/s. Build 36 min, model download 100 s, load 110 s, six tasks in 41.5 min.

| Task (repo type) | Result | Note |
|---|---|---|
| effort-demo, 1 | vault pass | |
| oss-sss, A | vault pass | one-line change |
| oss-sss, B | fail | patch applied; request hit the window limit (65,760 > 65,536) |
| interview-coach, 1 | empty patch | request hit the window limit (65,878 > 65,536) |
| oss-sss, C | empty patch | agent claimed tests passed; final submit step reported "action was not executed" |
| oss-sss, D | empty patch | same as C |

2 of 6 vault passes. The Sonnet-alone arm has passed the one overlapping task so far.

Diagnosis, unconfirmed: the empty patches are probably instrumentation (the agent likely committed, and the harness diffed against HEAD). Trajectories weren't saved. Batch 2 changes only that: diff against the base commit and save trajectories. Same model, flags and prompt. The two window overflows are left as real task failures for now.
