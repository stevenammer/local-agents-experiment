# Next leads: 2026 publications bearing on three questions

Scope and honesty rules for this file:

- I only report items I actually opened. Each item gives the URL I opened and the date I accessed it, Dec 14, 2026.
- Where I opened a summary rather than the original paper, I say so and mark the original NOT OPENED. Treat those claims as the summary's claims about the paper, not as checked against the paper itself.
- I haven't padded any question to five items. If I didn't open anything else that qualifies, I say so.
- I'm reading our design as: a frontier model plans or leads, a local or open-weight model does a large share of the repository work, the harness is kept minimal, token cost per accepted change is a primary measure, and the task set is small and sealed. If that reading is wrong, the supports and contradicts labels need rejudging, though the claims and denominators stand as reported.
- Denominators are stated for every claim. A percentage without its denominator isn't reported as a finding.

## Question 1: local or open-weight models doing real repository coding tasks under a frontier-model planner, with token or cost accounting

Two opened items qualify, and only the first is close to our design. I didn't open a third item that qualifies for this question, so I'm not inventing one.

### 1. Keep the frontier model in charge, give the legwork to a small local one

- Date: the summary says the paper it describes is arXiv:2611.33098, dated Nov 24, 2026. The summary page itself doesn't give me a separate publication date I can state with confidence.
- Link I opened: https://nowucca.com/research/frontier-leads-small-model-legwork/
- Accessed: Dec 14, 2026.
- Original paper: NOT OPENED. Everything below is the summary's account of it.
- What it claims: the frontier model leads every task start to finish and delegates subtasks such as reading code, running tests, and searching to subagents running a small local model, in a harness the summary calls Delegent. With a 27B model quantised to FP8 as the subagent, frontier cost on long-horizon coding fell to about a third of baseline, stated as 34 percent in the main result, and the number of tasks solved didn't move. Pricing the subagent at a commercial provider's rates instead of treating local compute as free put total cost at 38 percent of baseline rather than 33 percent. A second frontier model, tested on the hardest set only, only fell to 69 percent of baseline. Without the short instruction telling the frontier model to keep the main coding work and delegate the legwork, the weaker 2B subagent configuration solved 22 of 50 against 29 for the frontier model alone; with the instruction, the same configurations solved 29 to 30 of 50. Median long-horizon task time rose from 25 minutes to 38 minutes.
- Denominator: 50 tasks for the solved counts quoted above. The summary doesn't state the task count behind every cost percentage, so I can't give a denominator for those beyond the 50-task set it names for the ablation.
- Supports or contradicts our design: supports the planner plus local worker split and supports counting total cost with the local model priced in, not just frontier tokens. It also carries two warnings that cut against a naive version of our design. First, the saving depended heavily on which frontier model led, 34 percent of baseline in one case and 69 percent in the other, so a saving measured under one planner shouldn't be quoted as a property of the local model. Second, the frontier model kept the editing and deciding and only handed over legwork, which is a narrower claim than handing whole repository tasks to the local model. If our arm K does the latter, this item doesn't cover it.

### 2. Local-Splitter: A Measurement Study of Seven Tactics for Reducing Cloud LLM Token Usage on Coding-Agent Workloads

- Date: April 2026, as printed on the paper.
- Link I opened: https://arxiv.org/pdf/2604.12301
- Accessed: Dec 14, 2026.
- What it claims: seven tactics for cutting cloud token use when a small local model acts as a triage layer in front of a frontier cloud model, covering local routing, prompt compression, semantic caching, local drafting with cloud review, minimal-diff edits, structured intent extraction, and batching with vendor prompt caching. Local routing combined with prompt compression achieved 45 to 79 percent cloud token savings on edit-heavy and explanation-heavy workloads, and the full tactic set achieved 51 percent on RAG-heavy workloads. The authors' own headline is that the best tactic subset depends on the workload class.
- Denominator: four workload classes, 10 samples per workload, averaged across two runs. The local model was Llama 3.2 3B and the cloud model was Gemma 3 4B simulated locally, as the paper's table note states.
- Supports or contradicts our design: supports the idea that token savings from a local layer are real enough to measure tactic by tactic, and supports reporting savings by workload type rather than as one number. It doesn't support any particular saving for our run. The cloud side wasn't a frontier model, the tasks were workload classes rather than real repository tasks with pass or fail scoring, and 10 samples per workload is a small denominator. I'd treat it as a taxonomy of tactics worth stealing, not as evidence about repository coding outcomes.

Not counted: I opened one further search result for this question whose fetched page didn't contain the article the search result described, so I couldn't verify its claims from the page itself. It's excluded rather than reported from the search snippet, and it's marked NOT OPENED for reporting purposes.

## Question 2: evaluations of agent harness minimalism on mid-size open models

Three opened items qualify. They don't agree with each other, which is itself the useful finding: whether a minimal harness helps depends on model size and task type in these reports.

### 1. Beyond the Model: Demystifying Harness Effects in Software Engineering Agents

- Date: Sep 26, 2026, as printed on the paper.
- Link I opened: https://arxiv.org/html/2609.32459v1
- Accessed: Dec 14, 2026.
- What it claims: a systematic study comparing a lightweight harness, mini-SWE-agent, with a product-level harness, OpenCode, across ten open-weight models from the Qwen and DeepSeek families on SWE-bench Pro, ProgramBench, and GitTaskBench. Complex harnesses gave diminishing marginal gains on SWE-style issue repair as model capability improved, but could benefit stronger models on more complex and open-ended repository tasks. The authors then built NanoHarness, a lightweight modular harness on top of mini-SWE-agent, and analysed five components: tool registry, context compression, explicit planning, subagents, and lazy skills. Structured tool use and task-specific subagents gave the most stable improvements, while context compression and general subagents could hurt repository-generation performance. Combined, NanoHarness improved over mini-SWE-agent by 7.37 percentage points on Qwen3.7-Max and 6.21 percentage points on DeepSeek-V4-Pro.
- Denominator: 60 experimental configurations, being 3 tasks times 2 harnesses times 10 models, for the first study. The paper doesn't give me a single task count in the parts I opened that I can attach to the two NanoHarness improvement figures, so I'm not stating one.
- Supports or contradicts our design: supports starting from a minimal harness and adding components one at a time with measurement, which is close to our approach. It contradicts any assumption that minimal is simply best. On their numbers, selected additions to the minimal base bought several percentage points on the two named models, and the value of harness complexity flipped sign depending on task type. For our run, that means the harness is a variable to report exactly, not a neutral container.

### 2. What Compact MoE Models Reveal About Coding Harnesses

- Date: submitted Nov 28, 2026, as stated on the abstract page.
- Link I opened: https://arxiv.org/abs/2611.38385
- Accessed: Dec 14, 2026.
- What it claims: four compact open-weight mixture-of-experts models, Qwen3-Coder-30B-A3B, Nemotron-Nano-3-30B, gpt-oss-20b, and Gemma-4-26B-A4B, were evaluated across five harnesses, Codex CLI, OpenCode, mini-SWE-agent, SWE-agent, and the DeepSeek harness. Every model and every harness contributed exclusive successes, meaning tasks solved under one harness and not another, including on the subset with eligible outcomes and no grader timeouts across all configurations. On the jointly eligible issues, Qwen solved 100 in the DeepSeek harness and 101 in SWE-agent, with only 63 shared successes. Planning share varied most across harnesses, while editing and reading shares varied most across particular model and harness pairings.
- Denominator: 413 SWE-bench-Live MultiLang issues in the full grid, 411 jointly eligible issues for the Qwen comparison quoted above, and 8,260 retained results with 8,256 captured trajectories published.
- Supports or contradicts our design: supports treating harness choice as a measured variable for mid-size open models in exactly our size range, and supports paired analysis, because similar totals hid largely different solved sets, 100 against 101 with 63 shared. That last point matters for a 14-task run: totals alone can look identical while the underlying wins and losses differ, which is what our discordant pair count is for. It contradicts the assumption that a minimal harness is a neutral default whose results transfer to other harnesses. The abstract I opened doesn't rank mini-SWE-agent as best or worst overall, so I'm not claiming it does.

### 3. Mingbird: A Local-First Agent Harness Enabling Small Open Models to Complete Real Tasks

- Date: 2026, arXiv:2610.02001. The page I opened doesn't show an exact day, so I'm not stating one.
- Link I opened: https://arxiv.org/html/2610.02001
- Accessed: Dec 14, 2026.
- What it claims: at the one-to-nine-billion-parameter tier, the harness supplies almost all of the procedural control a large model supplies for itself, and small models fail by stopping with files missing, repeating one action, and reporting success without checking. The authors' harness, with eighteen mechanisms and executable completion checks that refuse a claim of completion when they fail, reached 0.886 on their matrix against 0.631, 0.479, and 0.405 for three open scaffolds. Disabling five of six completion-time checks cost 0.152 of the artifact score on held-out tasks.
- Denominator: a 288-cell matrix for the headline comparison, and 18 held-out tasks with three replications per cell for the completion-check ablation.
- Supports or contradicts our design: contradicts harness minimalism at small model sizes, and supports adding executable completion checks rather than trusting the model's own claim that it's done. The caveat is size. Their design tier is one to nine billion parameters, with larger models only as out-of-tier controls, so this doesn't settle what a mid-size model in the 27B to 35B range needs. It does suggest that if our local model is ever swapped for a much smaller one, the minimal harness assumption should be retested rather than carried over.

Not counted: the FreeHand paper is directly on harness minimalism, but I didn't open the original in this job, so it's NOT OPENED here and I'm not reporting its claims from search snippets. It's already covered as its own job in this queue.

## Question 3: known contamination problems with using a public repository's own history as a coding benchmark

Three opened items qualify. All three point the same way: a public repo's history contains the answers, in training data, in later versions of the files, or in the environment itself, unless the benchmark is built to stop that.

### 1. BenchChecker: Assessing the Credibility of Bug-Fixing Benchmarks for LLMs

- Date: 2026, arXiv:2610.19447. The page I opened doesn't show an exact day, so I'm not stating one.
- Link I opened: https://arxiv.org/html/2610.19447
- Accessed: Dec 14, 2026.
- What it claims: bug-fixing benchmarks suffer data contamination when test samples appear in training sets, because benchmarks are derived from popular open-source repositories that get incorporated into large training datasets, and the corresponding patches often remain in recent repository snapshots used for training. Their detector uses only textual model outputs together with public repository history, in two stages: a repository presence test and a patch presence test. Applying it to SWE-bench Verified and Multi-SWE-bench, filtering contaminated samples reduced reported resolution rates by more than 20 percent relative to the original rates on medium-difficulty tasks, and the top-10 leaderboard submissions dropped by more than 20 percent relative on those subsets.
- Denominator: six commonly used benchmarks for the overlap analysis, where over 85 percent of source repositories appeared in The Stack v2 and more than 50 percent of test samples' patches remained persistent in the repositories. Detection was evaluated on three models trained on The Stack v2, StarCoder-15B, StarCoder2-15B, and CodeGen2-16B, with AUC scores around 0.9 across the six benchmarks.
- Supports or contradicts our design: supports treating contamination as a measured risk with a number attached, not a boilerplate caveat, and supports keeping our task set sealed and its solutions out of public history. It contradicts any plan to build tasks from a public repo's merged fixes and assume the model hasn't seen them. The specific warning for us is the persistence finding: a patch merged before a model's training cutoff is likely sitting in the snapshot the model trained on, even if the benchmark task itself was assembled later.

### 2. Git History Is a Pangenome: Repetition in Code Training Corpora and What Deduplication Removes, Keeps and Misses

- Date: published Nov 23, 2026, as stated on the page I opened.
- Link I opened: https://arxivsignals.io/papers/2611.27154
- Accessed: Dec 14, 2026.
- Original paper: NOT OPENED. The page I opened is a summary and abstract listing, so the claims below are as that page states them.
- What it claims: code models are increasingly trained on the full history of repositories rather than a single snapshot, and deduplication tools built for snapshots don't remove the repetition a history contains. A typical repository's history holds the equivalent of 19 copies of its current code, and a mature repository holds 89. On benchmark answers specifically, a merged fix survives in a median of 18 later versions of the files it changed, so removing benchmark fixes needs a separate step that checks every version, not just the current one.
- Denominator: a pre-registered random sample of 306 public repositories, 25 mature projects, and the 12 repositories behind the SWE-bench benchmark.
- Supports or contradicts our design: supports checking every version of a file, not just the snapshot at task time, when judging whether an answer was available to the model. It contradicts the comforting version of decontamination where removing the fixing commit from a checkout is treated as enough. For a small sealed set drawn from our own repos, the practical implication is to record, per task, whether the fix or anything like it ever appeared in public history, rather than asserting the set is clean in general.

### 3. A Time-Consistent Benchmark for Repository-Level Software Engineering Evaluation

- Date: 2026, arXiv:2603.26137. The page I opened doesn't show an exact day, so I'm not stating one.
- Link I opened: https://arxiv.org/html/2603.26137
- Accessed: Dec 14, 2026.
- What it claims: evaluation of repository-aware systems is confounded by synthetic task design, prompt leakage, and temporal contamination between repository knowledge and future code changes. Their fix is to snapshot a repository at a fixed time, build any repository-derived knowledge only from artifacts available before that time, and evaluate on tasks derived from pull requests merged after it, in a matched A/B design where everything else is held constant. Their baseline study found file-level F1 rose monotonically from minimal to guided prompts, reaching 0.8081 on DragonFly and 0.8078 on React for the strongest model tested, which they read as prompt construction being a first-order benchmark variable rather than a packaging detail.
- Denominator: two open-source repositories, DragonFly and React, three Claude-family models, and four prompt granularities, in a baseline-only study. The authors state it doesn't yet claim gains from repository-knowledge augmentation.
- Supports or contradicts our design: supports a strict time boundary between what the system may know and where tasks come from, and supports holding the prompt fixed and reporting it exactly, since prompt detail alone moved their scores. It contradicts building task prompts from post-fix information, such as the fixing pull request's own description, without checking what that leaks. The limit is that it's a methodology paper with a baseline study on two repos, not a measurement of contamination in an existing benchmark, so it supports our procedure rather than quantifying our risk.

Not counted: I saw search results about later audits of SWE-bench Pro and about answer retrieval from git history inside evaluation containers, but I didn't open those items in this job, so they're NOT OPENED here and I'm not reporting their numbers from snippets. They're an obvious next lead if we want the runtime side of contamination, meaning what an agent can fetch during the run, as opposed to the training side covered above.

## What I'd do with these leads

- Price the local model in, every time. The strongest item for question 1 kept its saving after doing that, and reporting frontier tokens alone would have overstated it.
- Report the harness as part of the result. Two of the three question 2 items show the same model solving different tasks under different harnesses, so a pass count without the exact harness config isn't a portable claim.
- Write the contamination check per task, not per benchmark. The question 3 items agree that fixes persist in later versions and in training snapshots, so a general assurance isn't worth much next to a per-task record.
- Don't borrow anyone's percentage for our run. Every saving and score above comes with a denominator that isn't ours, and several come from summaries rather than originals, as marked.
