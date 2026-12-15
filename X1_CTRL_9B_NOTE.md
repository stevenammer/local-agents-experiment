# X1-CTRL-9B: 9B vs 35B-A3B on the same harness (one repeat each)

- Setup: Kaggle 2xT4, prebuilt llama.cpp b13304, truncation off, same flags, harness, 6 screening tasks and 25 minute cap. Only the model differs: Qwen3.5-9B Q4_K_M vs Qwen3.6-35B-A3B Q4_K_M.
- Vault pass: 9B 2 of 6, 35B 2 of 6, and the same two tasks passed for both. Run time 90 min (9B) vs 43 min (35B).
- Failure modes differ: the 35B lost two tasks to context overflow, while the 9B produced wrong patches on three tasks, timed out on one, and ended one with no patch.
- Reading: one repeat at n=6 is a signal, not evidence. The plan predicted the 35B would pass at least 2 more; the gap here is 0, and the claim is only falsified across 2 repeats. Replicates are the next step.
- Process note: a first attempt aborted because my truncation-off check searched the whole preflight trajectory, and the 9B printed the canary script there. The check now reads only the run config.

## Update after two repeats of each model
- 9B: 2/6 and 2/6 (same two tasks both times). 35B-A3B: 2/6 and 1/6. Run time 75 to 90 min (9B) vs 43 to 51 min (35B).
- The plan predicted the 35B would pass at least 2 more tasks than the 9B. Across two repeats the gap is 0 or reversed, so that prediction is falsified on these 6 tasks.
- Both models fail the same four tasks. That points at the task specs or the harness (the specs name failing tests that are not in the working tree), not at model size. Six tasks and two repeats cannot show a small model-size effect; the statement is "none detectable here".
- Next: a spec-fed arm that includes the failing tests in the task packet, one change at a time.
