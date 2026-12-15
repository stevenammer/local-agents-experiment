# Replicate variance notes (queue 9, job 13)

Date: Dec 14, 2026. The trigger: one batch passed a task that a later batch failed on identical settings. This note answers, from literature I actually opened, how much run-to-run variance is typical and what careful papers do about it. I don't treat a single pass/fail flip as a regression until it's replicated, and here's why.

## Sources

### 1. On Randomness in Agentic Evals
- OPENED: full HTML text, https://arxiv.org/html/2602.07150 (accessed Dec 14, 2026). I read the abstract, setup, and the variance results section. I didn't read every appendix table.
- What they did, in their words paraphrased: ten independent runs of six agent configurations on SWE-Bench-Verified, three models and two scaffolds, 60,000 trajectories total. The models were Qwen3-32B, a fine-tuned variant of it, and Devstral-2 at 123B. So the smallest model here is 32B and they call it medium sized. That's close to our 35B class, but it isn't a small model in the 7B sense, and it isn't our MoE model or our harness. Transfer to our setup is UNVERIFIED.
- Headline numbers, all theirs: single-run pass@1 estimates varied by 2.2 to 6.0 percentage points depending on which run you picked, with standard deviations exceeding 1.5 percentage points even at temperature 0.
- The row closest to us: Qwen3-32B on the R2E-Gym scaffold at temperature 0.6 averaged 23.9% with a standard deviation of 1.4 points, ranging from 21.4% to 26.4% across the ten runs. That's a 5.0 point spread on identical settings.
- Temperature 0 didn't fix it. The same model and scaffold at temperature 0 averaged 22.3% with a standard deviation of 1.8 points, ranging from 19.8% to 25.2%. They say variance never decreased at temperature 0 and sometimes increased, and they blame inference-engine nondeterminism such as floating-point precision, parallelization, hardware optimizations, and batching. Whether llama.cpp on one GPU has the same nondeterminism sources is UNVERIFIED from this paper, since their local runs used vLLM.
- Mechanism: trajectories diverge early, often within the first few percent of tokens, and the difference cascades into different strategies. Their case study has two temperature 0 runs identical for 93 tokens, then splitting into opposite outcomes.
- The envelope numbers: for one configuration, pass@1 was 34.4%, pass@5 was 52.9%, and pass-to-the-5 (all five attempts succeed) was 15.5%. So a task can be well inside the model's reach and still fail most single attempts.

### 2. Tau-bench (Tool-Agent-User Interaction Benchmark)
- OPENED: the ICLR 2025 conference PDF, https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf (accessed Dec 14, 2026). I read the abstract and introduction, not the full experiments.
- This isn't a coding benchmark and it isn't a small model. It's customer-service agents with a simulated user, and the headline model is gpt-4o. I'm including it only because it's the source of the pass-to-the-k reliability metric, which the first paper also uses.
- Their numbers: gpt-4o scored about 61% on the retail domain on a single attempt, and about 25% when all eight attempts had to succeed. Their point is that consistency across repeats is a different, harsher question than single-attempt success.

### Not opened
- NOT OPENED: everything else that search surfaced on this topic. I didn't open the secondary summaries, and I'm not quoting any numbers from search snippets. If a claim isn't tied to the two sources above, it isn't in this note.

## What this means for a six-task batch

- The literature spreads above come from a 500-task benchmark. Our batches are far smaller, so one flipped task moves our rate much more. That's plain arithmetic, not a literature claim: on six tasks, one task is about 16.7 percentage points. A pass in batch one and a fail in batch two is exactly what you'd expect from a task sitting near the model's success boundary, and it doesn't by itself show that anything regressed.
- It also doesn't show that nothing regressed. A flip is uninformative on its own. It becomes evidence only when the same arm is run again and the pattern holds or doesn't.
- Identical settings don't guarantee identical trajectories. Even at temperature 0, the opened paper found run-to-run spread, so "same config" isn't proof that a different outcome needs a config explanation. Our sampler settings for the two batches aren't stated in the job sheet, so I can't say how much of our flip is sampling versus engine nondeterminism. That's UNVERIFIED.

## What careful papers do about it

From the first paper's recommendations, paraphrased:

1. They estimate pass@1 from multiple independent runs per task, especially when they're measuring a small improvement. A single run per task is treated as a noisy sample, not a measurement.
2. They use statistical power analysis to decide how many runs they need for the effect size they care about, instead of picking a replicate count by habit.
3. They report pass@k and pass-to-the-k with k above 1, so the optimistic bound (solved at least once) and the pessimistic bound (solved every time) are both visible, instead of hiding behind one point estimate.
4. In their results table they report mean, standard deviation, minimum, and maximum across runs for every configuration. The spread is part of the result, not a footnote.
5. They test differences for statistical significance rather than eyeballing mean gaps. One of their examples is a 0.3 point mean difference that they call well within the noise given the standard deviations.

## Practical read for us

- Don't chase a single flipped task as a bug until the arm has replicates. The cheapest informative move is rerunning the identical arm and counting how often that task passes.
- Report our batches the way they do: per-task pass counts across replicates, plus the batch rate as a mean with its spread, not a lone percentage.
- If we compare two arms, the comparison needs enough replicates for the gap we claim. With six tasks, small gaps won't clear any reasonable bar, and we shouldn't pretend they do.
- Keep the exit class in the count. A flip caused by context overflow is a different signal from a flip where both runs submitted patches and only one passed. The variance literature above counts final pass/fail only, so it doesn't tell us how overflow-driven flips behave. That's UNVERIFIED, and it's worth separating in our own ledger before we borrow their numbers.
