# F11 repro-first arm (v10) result, screening only

Same 35B control as v5, v8 and v9, one change: the F11 instruction block (write and run a small reproduction of the named behavior before editing; don't treat passing visible tests as proof nothing needs fixing).

| run | arm | vault pass | clean-submit-empty |
|---|---|---|---|
| v5 | control | 2/6 | 2 |
| v8 | control repeat | 1/6 | 2 |
| v9 | F4 must-edit | 2/6 | 0 |
| v10 | F11 repro-first | 3/6 | 0 |

Per the pre-declared plan this is the "signal" outcome: 3/6 is one above the 1/6 to 2/6 baseline band, empties 0. It is one task of difference (one of the two tasks that returned empty patches in the controls now passes), n=6, one run. A signal that earns an exact repeat (v11, identical config), not evidence the arm works. Three runs end without a submit (exit 1); those are the next thing to look at.
