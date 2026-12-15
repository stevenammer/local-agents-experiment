# Kaggle batches v2 and v3 (Dec 14, 2026)

Screening tasks, 6 per batch, Qwen3.6-35B-A3B Q4 on 2xT4, mini-swe-agent. Scored by hidden vault tests (called "vault pass", not "accepted").

| Batch | Vault pass | Context overflow | Build |
|---|---|---|---|
| v2 | 1/6 | 3/6 | compile |
| v3 | 1/6 | 5/6 | prebuilt tried, fell back to compile |

Findings:
- No network or fetch commands in any of the 12 trajectories (lexical scan, `egress_check.py`). The "worker fetches the upstream fix" risk has no support in this data.
- The "agent committed, so the diff was empty" hypothesis is refuted: no `git commit` in any trajectory.
- Two empty patches were clean submissions with no edits. The task text names failing tests that aren't in the working tree, so the agent ran the visible tests, saw them pass, and called the code correct. One-change test next: give the agent a frontier-written spec packet.
- Context overflow is the main failure. One-change test next: lower observation truncation (config T4k).
- Prebuilt llama.cpp release ran but saw no CUDA device (libcuda sits in a non-standard directory). Hypothesis: add that directory to the library path before the probe.
- A task that passed in an earlier batch failed here: replicate variance is real, so single runs mean little.
