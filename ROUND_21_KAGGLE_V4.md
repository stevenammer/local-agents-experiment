# Round 21: Kaggle v4 (prebuilt binary + shorter tool output)

Setup change vs v3: (1) prebuilt llama.cpp CUDA build with the real libcuda directory put first on LD_LIBRARY_PATH (v3 printed "Available devices: (none)"; v4 sees both T4s), so no 36 minute compile; (2) tool output truncation lowered from 10000 to 4000 characters (head and tail 2000), verified applied by reading the saved trajectory config. Same 6 screening tasks, same model and window.

| Run | Vault pass | Context overflow | Wall time |
|---|---|---|---|
| v2 (default truncation) | 1 of 6 | 3 of 6 | 93 min |
| v3 (default truncation) | 1 of 6 | 5 of 6 | 92 min |
| v4 (4000 truncation) | 3 of 6 | 2 of 6 | 56 min |

Reading it: v4 is one run. Replicates of the same setting already varied (an earlier batch passed 2 of 6), so this is a signal, not proof. A control (v5: v4 with truncation back to default, same binary) is running to separate the truncation effect from run-to-run variance.

Also: one Claude-alone run on a task where the free model submitted an empty patch also failed the hidden tests, so the spec text (which names failing tests that are not in the working tree) is a limit for both arms.

Screening results are "vault pass", not "accepted".
