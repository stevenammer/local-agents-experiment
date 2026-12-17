# Qwen4-35B-A3B on Kaggle: three runs, same result (Dec 17)

Short answer: it held. All three runs passed 3 of 6 hidden-test tasks, and they were the same three tasks every time.

| Task | Run 1 (Dec 15) | Run 2 (Dec 15) | Run 3 (Dec 17) |
|---|---|---|---|
| T1 | pass | pass | pass |
| T2 | fail | fail | fail |
| T3 | fail | fail | fail |
| T4 | fail | fail | fail |
| T5 | pass | pass | pass |
| T6 | pass | pass | pass |

Setup: Qwen4-35B-A3B (UD-IQ4_XS), llama.cpp server, Kaggle 2x T4, 65,536-token window. Patches were scored offline against hidden acceptance tests (pass = tests exit 0). Run 3 took 84 minutes. All six run-3 patches applied cleanly.

## What this means
- The 3 of 6 repeats, so it isn't luck. That meets the three-runs-a-side rule set before the experiment.
- The passes are the small, single-file fixes. The fails are the larger multi-part changes. T2 has never been passed by any free model in this experiment.
- It's still a 6-task screening set. It shows the result is stable. It doesn't prove this model beats the older 35B control (which ranged 1 to 3 of 6). That needs a wider task set.

## Caveat
- The notebook pulls a prebuilt llama.cpp build, and it moved between runs (b13335 in run 1, b13410 in run 3). Model, quant, settings and tasks stayed the same, and the score didn't move.
