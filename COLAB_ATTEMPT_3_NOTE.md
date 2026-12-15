# Colab attempt 3 (v3 notebook): failed at the preflight, 0 of 6 tasks run

Dec 15, 2026. Qwen3.5-9B Q4_K_M, llama.cpp prebuilt b13304, T4, `-c 65536`. Colab is a separate batch; it is not pooled with Kaggle.

What worked: prebuilt llama.cpp (44 s), model download 5.68 GB (48 s), server load (130 s), speed step.
What failed: the preflight `mini` run hit its 300 s timeout. No task ran, no patch exists, nothing was scored. Same stage as attempt 2.

Evidence from the server log tail (read, not inferred):
- The first 3001-token prefill ran at 22.4 tok/s (cold start). Later requests prefilled at about 697 tok/s (1377 tokens in 1.98 s). Decode was about 19 tok/s. So slow prefill is not the blocker.
- The context grew to 18,536 tokens, with about 270 generated tokens per step, so the agent kept looping on a one-line echo task.

Hypothesis (untested): thinking output makes each step about 14 s, so the preflight can't finish in 300 s. Next single change: turn thinking off on the server and cap the preflight steps, then read the preflight trajectory to confirm why it didn't stop. Needs the owner's OK before it runs.
