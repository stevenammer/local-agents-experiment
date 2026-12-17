# Colab lane log: Qwen3.5-9B on a free/included T4 (Dec 15 to 17, 2026)

Goal: a second free GPU lane beside Kaggle, running a smaller 9B model on the same harness. Short version: it took six tries to get one run to reach the actual tasks, and most of that was me breaking my own fixes.

| Try | What happened | Real cause |
|---|---|---|
| 35B run, Dec 15 | Finished and saved, but every task hit the time cap with 0 patch bytes | 35B too slow on one T4 for the cap |
| 9B v2, v3 | Stopped at the start-up check | The 9B model ignored "run one command" and explored instead (see below). I misread this at the time as a speed problem |
| 9B v4 | No CUDA build to download, and the compile fallback timed out | Build path |
| 9B v5 | Hung silently | Two fixes from earlier tries were lost when I rebuilt the notebook: a filter that skips a broken driver library, and killing the model server at the end |
| 9B v6 | Setup fine in 6 minutes, then stopped at the start-up check again | The harness wraps even a one-line check in its "analyze the codebase" template, and the 9B runs `ls -la`, `pwd`, `find`, `ls -la /`, `ls /content` instead of the one command |
| 9B v7 | Start-up check passed at 5.8 minutes; first 9B Colab run ever to reach the tasks. Results pending | One change: the check now passes if any tool call ran end to end, counted in code, instead of asking the model to obey |

A correction I owe: I first said v3 fixed speed and v4/v5 lost it. Wrong. The slow number came from a cold first request; real prompt processing in the v6 server log was about 918 tokens a second. Speed was never the blocker.

What came out of it, both premise-shaped (make it code, not prompt):
- `colab/guards/nb_regress.py` checks that must-keep fixes survive into each new notebook version. On v3 to v5 it flags both lost fixes. On v6 to v7 it passes.
- The exploration habit is now a design target: `context-pack/context_pack.py` does the looking around in code and hands the model a pack, and a command gate (in progress) answers exploration commands without running them.

Notebooks: `colab/la-batch-colab-9b-v6.ipynb` and `-v7.ipynb`. The task list is empty in these copies on purpose.
