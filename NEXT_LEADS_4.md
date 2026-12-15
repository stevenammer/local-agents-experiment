# Next leads 4: three more 2026 sources on evaluating local models for code review or patch verification

Date-stamp: Dec 14, 2026. I checked the prior leads files on disk first so these don't repeat them: ~/workspace/night-queue2/out/NEXT_LEADS.md, ~/workspace/night-queue4/out/NEXT_LEADS_2.md, and ~/workspace/night-queue6/out/NEXT_LEADS_3.md (all OPENED on disk, read Dec 14, 2026, titles checked). None of the three below appears in those files. All three are 2026 arXiv preprints, so treat them as unreviewed until you check otherwise. I opened each abstract page, and the full HTML for two of them. Claims below are what the opened pages say, not my own results.

## 1. FineCR: A Fine-Grained Benchmark for Evaluating LLMs on Raising Code Review and its Resolution

- Authors: Taufiqul Islam Khan, Shaowei Wang, Haoxiang Zhang, Muhammad Asaduzzaman. The full text I opened lists affiliations at the University of Manitoba, Queen's University, and the University of Windsor.
- Date: submitted Dec 1, 2026, per the abstract page.
- Link: https://arxiv.org/abs/2612.01019
- Status: OPENED (abstract page and full HTML at https://arxiv.org/html/2612.01019, both accessed Dec 14, 2026).
- Why it matters here: it evaluates both sides of review with the same comments, raising issues and resolving them, across 500 manually verified review comments from 240 pull requests grouped into 349 instances. It ran Qwen3-Coder-30B-A3B and Qwen3.5-9B, which are close cousins of your local setup, and both raised every reviewer issue in only about a quarter of instances while their resolution patches were judged correct far more often. If you're thinking of using a local model as a reviewer rather than an author, this says that's the weaker direction and gives you a way to measure it.

## 2. GoodCodeBench: Evaluating Repository-Level Maintainability Agents from Real Code Reviews

- Authors: Peiyang Liu, Liang Wang, Nan Yang, Furu Wei, Xi Wang, Wei Ye.
- Date: submitted Dec 4, 2026, revised Dec 8, 2026 in the version I opened, with a newer version dated Dec 9, 2026 noted on the page.
- Link: https://arxiv.org/abs/2612.07307v3
- Status: OPENED (abstract page, accessed Dec 14, 2026). The newer version and the full text are NOT OPENED, so numbers here are the v3 abstract's numbers.
- Why it matters here: it's a patch verification design you could borrow. Patches first have to compile and keep existing tests passing, then three LLM judges from distinct model families plus static complexity and duplication checks grade whether the review was actually resolved. Across 13 models and 1,300 runs, most patches kept tests green, yet about half of those test-passing patches still failed maintainability review. That's direct evidence that "tests pass" is a weak acceptance gate for local model patches, and it sketches a stronger one.

## 3. Can Coding Agents Verify Their Own Diagnoses?

- Author: Junyi Yang. The full text I opened lists an independent researcher affiliation in Beijing and LeapTech, LLC.
- Date: submitted Dec 6, 2026, last revised Dec 11, 2026, per the abstract page.
- Link: https://arxiv.org/abs/2612.09483
- Status: OPENED (abstract page and full HTML at https://arxiv.org/html/2612.09483v1, both accessed Dec 14, 2026). Note the HTML I opened is v1 while the abstract page describes v2, so body details could have shifted between versions. That isn't verified either way.
- Why it matters here: it tests patch verification by local checkpoints directly, Qwen3-1.7B and Qwen3.5-9B, asking whether the model can pick an executable input that distinguishes two candidate edits. Model-selected probes verified no more patch choices than matched non-distinguishing execution, while preselected distinguishing inputs did better. For your verify loops, the lesson is that letting the small model choose its own check may add nothing over a format-matched control, so the check selection itself needs evaluating, separately from patch correctness.

## What I'd do with these three

My judgment: read FineCR first if a local reviewer role is on the table, since it measures the exact gap and uses models near your class. Borrow GoodCodeBench's two-gate shape, tests first and an independent review second, before trusting any pass rate from your own runs. And if you build a self-verification step, include the non-distinguishing control from the third paper, or you won't know whether the verification step earned its tokens.

## Flags

- All three are preprints. Peer review status isn't verified from the pages I opened.
- GoodCodeBench's full text and latest version are NOT OPENED. The other two papers' PDFs are NOT OPENED; I read abstract plus HTML.
- I didn't open any of the benchmarks these papers cite, so comparisons to earlier code review benchmarks aren't verified here.
