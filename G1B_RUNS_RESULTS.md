# G1b submit-gate runs, Dec 16 to 17, 2026 (Kaggle, free GPU)

Setup for all three: Kaggle 2x T4, Qwen3.6-35B-A3B 4-bit, llama.cpp b13335 prebuilt, mini-swe-agent 2.4.6, the same six screening tasks (labeled T1 to T6 here; task ids stay private), 25-minute cap per task. Patch bytes and minutes were read from each run's Kaggle output page. **Passes are not scored yet**: hidden-test scoring runs on my laptop, so every row below is "did it hand back a patch", not "did it work".

The gate: when the model submits an empty patch, the harness refuses the submit and tells it to make a change (run 1). Run 2 also refuses a patch that only touches comments.

| Task | Control (la-v17-pinned) min / bytes | Gate run 1 (la-g1b-v1) min / bytes | Gate run 2 (la-g1b-v2) min / bytes |
|---|---|---|---|
| T1 | 5.7 / 793 | 5.1 / 811 | 4.8 / 758 |
| T2 | 25 cap / 0 | 25 cap / 65849 | 17.2 / 1279 |
| T3 | 9.6 / 0 (empty) | 5.8 / 2837 (comments only, 1 refusal) | 9.9 / 4255 |
| T4 | 9.1 / 6071 | 11.6 / 7020 | 8.3 / 6902 |
| T5 | 4.5 / 706 | 8.0 / 1811 | 12.1 / 1501 |
| T6 | 1.3 / 936 | 11.8 / 918 (1 refusal, then a real fix) | 14.1 / 0 (2 refusals, 126 turns, submitted empty) |

Endings that weren't a usable patch: control 2 (one cap, one empty), gate run 1 2 (one cap, one comment-only), gate run 2 1 (one empty after refusals).

What I can and can't say:
- Empty submits went from 1 to 2 of 6 in controls to 0 and 1 of 6 under the gate. That's two runs a side at most, so it's noise-level. The prereg says no "better" until three runs a side and scored passes.
- The comment rule in run 2 never fired, so run 2 says nothing about it. T3 going from comment junk to a 4 KB patch came with 0 refusals: that's run-to-run variance, not the gate.
- T6 is the warning: the control hands back a patch in 1.3 minutes, and gate run 2 spent 14 minutes and 126 turns, got refused twice, and still submitted empty. A gate can push a model into thrashing. I'm reading that trajectory before run 3.
- Not done yet: score passes, read the patch files for junk, run 3.
