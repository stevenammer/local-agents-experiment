# F4 must-edit arm (v9) result, screening only

Setup: same 35B control as v5 and v8, one change (the F4 instruction block inserted into the stock prompt template). Receipt confirms the block was applied and truncation was off.

| run | vault pass | clean-submit-empty | minutes |
|---|---|---|---|
| v5 | 2/6 | 2 | 42.5 |
| v8 (repeat of v5) | 1/6 | 2 | 51.1 |
| v9 (F4) | 2/6 | 0 | 46.5 |

Reading, per the plan written before the result: empties fell from 2 to 0 on the two tasks that always had them, passes stayed inside the 1/6 to 2/6 baseline band. That is outcome B in the plan: the instruction changed behavior (empty submits became real patches) but those patches don't pass the vault tests. n=6, one run: a signal about mechanism, not evidence the arm helps. Next: check how close the new patches are, then try the repro-first arm (F11).
