# Local agents experiment: a field guide

*Updated December 17, 2026. Written with AI help, in my voice, from my newsletters and the files in this repo. Every score here is a screening result on a small task set, and I say so every time.*

## The short version

I build with AI agents, and I was burning through my subscriptions fast. So I'm testing a simple idea. Let the expensive model do the thinking: plan, write the spec, review. Let a free or local model do the typing.

It's not proven yet. It's also not dead. The honest status: early, with a few real findings and plenty still untested.

## How it works

- A frontier model plans and writes the spec, then stops.
- A script runs the build loop, so no expensive model sits there waiting.
- A local model on a 4-core mini PC, or a free GPU model on Kaggle, writes the code.
- Tests the builder never sees decide pass or fail. I call that a "vault pass," never "accepted."
- A fresh reviewer gets a small packet: the spec, the change, the test result.

I wrote the pass rules down before the runs and froze them. [PREREG.md](PREREG.md)

## The part where my own test was wrong

My first score said my best local model solved 2 of 10 coding tasks. When I opened it up, only 12 of 70 runs had actually tested any code. Some prompts didn't fit the model. Some model files were missing. Most answers couldn't even be read.

That wasn't a result. It was a broken ruler. So now the rule is "not yet" before "doesn't work." If a number moves, I find out why before I believe it.

## What I've found so far

- **The real problem was running out of room.** On the free 35B model, 2 or 3 of every 6 tasks filled the model's memory window and quit without handing anything in. Every prompt trick I tried landed inside the noise. A bigger window removed the overflow but brought more empty hand-ins. Telling the model to read less didn't change what it did.
- **A newer model held steady.** Qwen4-35B passed the same 3 of 6 hidden-test tasks in three separate runs. It's stable. Six tasks can't show it's better than the older model. [Three runs, same result](QWEN4_THREE_RUNS_DEC17.md)
- **Getting the free GPU to work took four tries.** Each failure got one change and a rerun. Then the model wrote a fix in 3.1 minutes and the hidden test passed it. One task, one run, not a rate.
- **Trimming my setup cut startup load.** A lean scripted task starts at 21,240 tokens instead of 52,422. I haven't measured whether it writes worse code.
- **Plain code sets the bar.** On a blind test of realistic notes, simple rules with no model scored 2/10, 7/10 and 4/10 across the jobs. That's the bar a small local model has to clear next. [Results](effort-bench/RESULTS_DEC17.md)

## Two free workers

Muse and Dots are two free AI assistants that pick up jobs from a shared Drive folder. Muse writes code, Dots does research and review. I write the instructions and check every result before it goes anywhere. Both are paused right now because their free weekly limits ran out.

## Honest limits

- Six tasks per run is screening, not evidence.
- 15 of the 20 public tasks come from one repo.
- The comparison that matters, cheap workers against the big model alone on 14 sealed tasks, hasn't run yet.
- Local coding is slow, about an hour per try on the mini PC.

## If you only check one thing

Read [The part where my own test was wrong](README.md#the-part-where-my-own-test-was-wrong). It's why every number in here comes with a label.

## Receipts

- [README](README.md), with the full running log
- [Pass rules](PREREG.md) and [how the experiment runs](PROCESS.md)
- [Free GPU coding runs](G1B_RUNS_RESULTS.md)
- [Qwen4 three runs](QWEN4_THREE_RUNS_DEC17.md)
- [Plain-code bench](effort-bench/RESULTS_DEC17.md)
