# Round 24: Kaggle v5 control (truncation off)

Same prebuilt llama.cpp binary, same 6 screening tasks, same model and window as v4. One change: the 4000-character observation truncation (T4k) is OFF.

| batch | vault pass | context overflow | wall minutes |
|---|---|---|---|
| v2 (compiled) | 1/6 | 3/6 | 93 |
| v3 (compiled) | 1/6 | 5/6 | 92 |
| v4 (prebuilt, T4k on) | 3/6 | 2/6 | 56 |
| v5 (prebuilt, T4k off) | 2/6 | 2/6 | 43 |

Read: with the same binary, overflow was 2/6 with truncation and 2/6 without, so the drop from v3 to v4 came mostly from the prebuilt binary (both GPUs visible), not from truncation. Pass count 3/6 vs 2/6 is one task, well inside replicate variance at n=6. This is a signal, not evidence. Two of the five tasks that passed or failed differently between v4 and v5 ended with an empty patch after a clean submit, which points at the spec problem (failing tests named in the task text are not in the working tree), not the model.

Screening results are "vault pass", not "accepted".
