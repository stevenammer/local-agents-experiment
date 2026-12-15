# Job 4: LITERATURE_VERIFIED.md

Read date for every source below: 2026-12-14. I cite only pages I actually opened that day. Where I didn't open a full text or a results section, I say NOT OPENED and I don't fill the gap from memory. Applicability lines are my judgment, not the papers' claims.

## 1. Freehand, arXiv 2612.02442

- Title: "Freehand: The Bitter Lesson Comes to Agent Harnesses" (https://arxiv.org/abs/2612.02442, read 2026-12-14).
- Date: submitted 1 Dec 2026, v2 revised 9 Dec 2026 (https://arxiv.org/abs/2612.02442, read 2026-12-14).
- Abstract claim: a minimal harness that gives the model a shell, its own memory, and a meter outscores each model's first party harness in all 11 settings, by 5.1 points on average at 45% lower cost in v2, and the other harnesses take 17 to 62% longer in a controlled rerun (https://arxiv.org/abs/2612.02442, read 2026-12-14). Note the cost figure changed between versions, so don't cite a cost cut without naming the version.
- Results section: NOT OPENED. I opened the abstract page only, so benchmark names, task counts per setting, and per setting scores are UNVERIFIED in this run.
- Benchmark and denominator: five domains, three frontier model families, 11 settings, per the abstract (https://arxiv.org/abs/2612.02442, read 2026-12-14). Anything finer is UNVERIFIED here.
- Peer reviewed: no venue is stated on the arXiv page I opened, so peer review is UNVERIFIED (https://arxiv.org/abs/2612.02442, read 2026-12-14).
- Applies to a local model coding agent with a frontier planner: only partly, because the abstract itself says first party harnesses win again with lower tier models, so the minimal harness lesson is aimed at the frontier planner side, not at the weaker local executor (https://arxiv.org/abs/2612.02442, read 2026-12-14).

## 2. REM, arXiv 2610.27377

- Title: "REM: What to Store, When to Recall, What to Forget in Experience Memory for Coding Agents" (https://arxiv.org/abs/2610.27377, read 2026-12-14).
- Date: submitted 19 Oct 2026 (https://arxiv.org/abs/2610.27377, read 2026-12-14).
- Abstract claim: REM consolidates each trajectory into a phase structured document, injects it at task start, withholds the costlier implementation record until an in loop gate detects struggle, then evicts that record after one exposure, reaching 68.7% versus 55.6% match@1 and 27.6% versus 24.9% resolution at 17% lower cost (https://arxiv.org/abs/2610.27377, read 2026-12-14).
- Results claim: the full text says the resolution gap is +2.7 points, per replicate counts beat no memory in every replicate, cost falls from 452K to 374K cost weighted tokens per task, and the paired difference isn't significant at this size, with exact McNemar p=0.22 (https://arxiv.org/html/2610.27377, read 2026-12-14). It also says summaries and raw trajectories, even oracle retrieved ones, don't raise resolution (https://arxiv.org/html/2610.27377, read 2026-12-14).
- Benchmark and denominator: SWE-ContextBench Lite, 99 repository level bug fixing tasks, a pool of 300 solved trajectories, Claude Sonnet 4.5 as the default agent, three replicates pooled as 297 task runs for the main contrast (https://arxiv.org/html/2610.27377, read 2026-12-14).
- Peer reviewed: the HTML full text prints a workshop title, "Continual Learning for Enterprise AI Agents (CLEA)", but acceptance and peer review status are UNVERIFIED from the pages I opened (https://arxiv.org/html/2610.27377, read 2026-12-14).
- Applies: yes, it's directly on point for a planner that stores compact phase structured notes from prior local runs and only injects raw detail when the local agent is stuck, but the effect size here is small and not significant on resolution.

## 3. AgentCL, arXiv 2606.02461

- Title: "AgentCL: Toward Rigorous Evaluation of Continual Learning in Language Agents" (https://arxiv.org/abs/2606.02461v2, read 2026-12-14).
- Date: submitted 1 Jun 2026, v2 revised 2 Jun 2026, with a latest version v3 dated 26 Sep 2026 noted on that page (https://arxiv.org/abs/2606.02461v2, read 2026-12-14). I read the v3 PDF for results (https://arxiv.org/pdf/2606.02461v3, read 2026-12-14).
- Abstract claim: controlled compositional streams, where earlier sub solutions are intentionally reusable later, distinguish memory designs better than naive streams, and naive or held out settings can expose memory induced degradation (https://arxiv.org/abs/2606.02461v2, read 2026-12-14).
- Results claim: on CodeEval-Pro the standard deviation of complex task accuracy across methods is 9.4 and 8.8 in the two dependent stream passes versus only 3.0 and 1.9 in the conventional stream (https://arxiv.org/pdf/2606.02461v3, read 2026-12-14). The v3 PDF is marked "Preprint." on its first page (https://arxiv.org/pdf/2606.02461v3, read 2026-12-14).
- Benchmark and denominator: coding, deep research, and language understanding or reasoning streams; the table I opened lists CodeEval-Pro at 48 subtasks leading to 48 complex tasks, BrowseComp+ at 308 subtasks leading to 100 complex tasks, AgentBoard BabyAI at 28 plus 28, ScienceWorld at 90 tasks, and MMLU-Pro at 300 tasks (https://arxiv.org/pdf/2606.02461v3, read 2026-12-14).
- Peer reviewed: it's labeled a preprint in the PDF I opened, and no venue is stated on the abstract page, so peer review is UNVERIFIED (https://arxiv.org/pdf/2606.02461v3, read 2026-12-14).
- Applies: yes as an evaluation warning, because it says you can't tell whether planner memory helps unless your task stream contains known reusable sub solutions and held out tasks where memory shouldn't help.

## 4. Procedural memory, arXiv 2606.23127

- Title: "Managing Procedural Memory in LLM Agents: Control, Adaptation, and Evaluation" (https://arxiv.org/abs/2606.23127v1, read 2026-12-14).
- Date: submitted 22 Jun 2026 (https://arxiv.org/abs/2606.23127v1, read 2026-12-14).
- Abstract claim: the AFTER benchmark has 382 realistic enterprise tasks across six professional roles and 22 procedural skills, one refinement round improves aggregate performance by 3.7 to 6.7 points, and skills evolved from diverse multi model traces reach 73.1% cross model test accuracy (https://arxiv.org/abs/2606.23127v1, read 2026-12-14). It also says some skills generalize while others become role specific and lose effectiveness under transfer (https://arxiv.org/abs/2606.23127v1, read 2026-12-14).
- Results section: NOT OPENED. The PDF fetch timed out in this run, so per role, per model, and per split numbers beyond the abstract are UNVERIFIED here.
- Benchmark and denominator: AFTER, 382 enterprise tasks, six roles, 22 skills, with local improvement, cross task, cross role, and cross model settings (https://arxiv.org/abs/2606.23127v1, read 2026-12-14).
- Peer reviewed: no venue is stated on the arXiv page I opened, so peer review is UNVERIFIED (https://arxiv.org/abs/2606.23127v1, read 2026-12-14).
- Applies: partly, because it supports refining a stored procedure once and building it from varied traces, but it's enterprise workplace tasks, not repository bug fixing, so don't import the point gains into a coding agent estimate.

## 5. The Complexity Trap lead

- Title: "The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management" (https://arxiv.org/abs/2508.21433, read 2026-12-14).
- Date: submitted 29 Aug 2025, v3 revised 27 Oct 2025 (https://arxiv.org/abs/2508.21433, read 2026-12-14).
- Abstract claim: simple observation masking halves cost relative to the raw agent while matching, and sometimes slightly exceeding, LLM summarization solve rate, and a hybrid cuts cost a further 7% versus masking and 11% versus summarization (https://arxiv.org/abs/2508.21433, read 2026-12-14).
- Results section: NOT OPENED in this run. I opened the abstract page only, so per model cost and solve rate tables are UNVERIFIED here, and I won't restate the earlier round's table as if I'd rechecked it.
- Benchmark and denominator: SWE-agent on SWE-bench Verified across five model configurations, plus initial OpenHands evidence, per the abstract (https://arxiv.org/abs/2508.21433, read 2026-12-14). The task count denominator is UNVERIFIED from the page I opened.
- Peer reviewed: no venue is stated on the arXiv page I opened, so peer review is UNVERIFIED (https://arxiv.org/abs/2508.21433, read 2026-12-14).
- Applies: yes, because masking old tool observations is a cheap context lever for a local executor whose context is the scarce resource, and it doesn't need a frontier model call to summarize.

## 6. CompactionBench lead

- Title: the PDF title reads "Benchmarking Long-Horizon Agent Context Compaction with CompactionBench" (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Date: UNVERIFIED from the PDF pages I opened. The PDF is headed "Preprint." and I didn't find a submission date in the pages I read (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Abstract claim: across 13.5M GitHub Copilot agentic coding sessions from 3.2M users and 760M LLM calls, only 7.8% of sessions trigger compaction but they account for 44.2% of total token consumption, and their APEC mechanism cuts total cost by up to 25.4% and execution time by 9.6% across frontier models (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Results claim: the production trace is June 2026 Copilot sessions in Visual Studio and VS Code, the median compaction event drops 72.9% of prompt tokens, and median cache hit rate falls from 99.0% before compaction to 27.0% after (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14). Short quote: "the median event drops 72.9% of prompt tokens" (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Benchmark and denominator: production denominator is 13.5M sessions, 3.2M users, and 760.5M LLM calls in Table 1a; the CompactionBench task count is UNVERIFIED from the pages I opened (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Peer reviewed: it's labeled a preprint in the PDF, so don't cite it as peer reviewed (https://www.microsoft.com/en-us/research/wp-content/uploads/2026/10/CompactionBench_preprint.pdf, read 2026-12-14).
- Applies: partly, because the trace shows compaction is rare but token heavy in production, yet a local llama.cpp setup doesn't have the same prefix cache pricing, so the cost mechanism doesn't transfer one for one.

## 7. MemDev-Bench lead

- Title: "MemDev-Bench: Does Memory Help Code Agents? Benchmarking Memory Systems over Real Repository Histories" (https://arxiv.org/abs/2610.27524, read 2026-12-14).
- Date: submitted 20 Oct 2026 (https://arxiv.org/abs/2610.27524, read 2026-12-14).
- Abstract claim: the benchmark pairs each task with relevance annotated earlier tasks from the same repository and produces 4,869 historical tasks for 555 base tasks, and it finds memory mainly helps localization and editing, memory also causes failures on otherwise solvable tasks, and raw historical trajectories substantially reduce steps versus memory systems (https://arxiv.org/abs/2610.27524, read 2026-12-14).
- Results section: NOT OPENED in this run. I opened the abstract page only, so resolution percentages, step reductions, and token counts from its tables are UNVERIFIED here.
- Benchmark and denominator: 4,869 historical tasks for 555 base tasks, per the abstract (https://arxiv.org/abs/2610.27524, read 2026-12-14). The evaluated subset denominator is UNVERIFIED from the page I opened.
- Peer reviewed: no venue is stated on the arXiv page I opened, so peer review is UNVERIFIED (https://arxiv.org/abs/2610.27524, read 2026-12-14).
- Applies: yes as a caution, because it says stored history can make a coding agent fail tasks it could otherwise solve when it reuses memory without reassessing fit, which is exactly the risk in a planner supplied memory.

## 8. SWE-MEM lead

- Title: "SWE-MEM: Learning Adaptive Memory Management for Long-Horizon Coding Agents" (https://aclanthology.org/2026.emnlp-main.1312/, read 2026-12-14).
- Date: October 2026, in the Proceedings of the 2026 Conference on Empirical Methods in Natural Language Processing, pages 29855 to 29881 (https://aclanthology.org/2026.emnlp-main.1312/, read 2026-12-14).
- Abstract claim: SWE-MeM trains agents with synthesized memory management trajectories and Memory-aware GRPO, and reaches 43.4% and 60.2% resolve rate on SWE-Bench Verified with 4B and 30B models respectively (https://aclanthology.org/2026.emnlp-main.1312/, read 2026-12-14).
- Results section: NOT OPENED. I opened the anthology abstract page only, so model names, context budget, baselines, and denominator details beyond the benchmark name are UNVERIFIED in this run.
- Benchmark and denominator: SWE-Bench Verified resolve rate for a 4B model and a 30B model, per the abstract (https://aclanthology.org/2026.emnlp-main.1312/, read 2026-12-14).
- Peer reviewed: it's published in EMNLP 2026 proceedings on the anthology page I opened, which also lists a SAC Highlight Award (https://aclanthology.org/2026.emnlp-main.1312/, read 2026-12-14).
- Applies: only weakly, because it's a training framework, so you can't expect those resolve rates from prompting an untrained local model, though the idea that the agent should decide when to compress is reusable.
