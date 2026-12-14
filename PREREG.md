## PREREG (frozen in S2)
- **Primary metric:** subscription tokens per accepted change. The four token types are reported separately, plus a total weighted 1/1/1/1.
- **Accepted means:** a vault pass plus an Opus pass. In screening, a vault pass alone.
- **Secondary metrics:** pass rate, wall time, GPU minutes, ladder steps, Steven's minutes.
- **Arms:**
  - A: Sonnet alone.
  - K: Kaggle model, driven by a script.
  - L: laptop model, driven by a script.
  - No model drives between dispatch and receipt.
- **Win:** at least 50% fewer tokens per accepted change than A, with the pass rate no more than 2 of 14 below A. Exact McNemar on the discordant pairs; smaller gaps are reported as "can't tell".
- **Failures count.** Timeouts are failures.
- **Test defect during the run:** drop the task from every arm and log proof both ways. Correcting a test needs Steven.

