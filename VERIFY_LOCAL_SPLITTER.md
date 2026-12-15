# Verify Local-Splitter seven tactics

Date accessed: Dec 14, 2026.

## Source status

- OPENED, primary: https://arxiv.org/pdf/2604.12301 , the full PDF text of "Local-Splitter: A Measurement Study of Seven Tactics for Reducing Cloud LLM Token Usage on Coding-Agent Workloads," April 2026. I read the abstract, the tactics section, the evaluation setup, and the results tables.
- NOT OPENED: the code repo it links. I didn't rerun anything.
- Prior context I read first: `~/workspace/night-queue3/out/local_splitter_tactics.md`. Its numbers match what I read in the primary PDF. The corrections and precisions below are the only changes I'd make to it.

## Exact tactic names

The abstract lists them in this order, and section 3 gives each one a heading. Six headings match the abstract wording. T7 doesn't quite, so I'm flagging it rather than smoothing it over.

1. T1, local routing. Section 3.1 heading: Local routing.
2. T2, prompt compression. Section 3.2 heading: Prompt compression.
3. T3, semantic caching. Section 3.3 heading: Semantic caching.
4. T4, local drafting with cloud review. Section 3.4 heading: Local drafting with cloud review.
5. T5, minimal-diff edits. Section 3.5 heading: Minimal-diff edits.
6. T6, structured intent extraction. Section 3.6 heading: Structured intent extraction.
7. T7, batching with vendor prompt caching in the abstract, but Batching and vendor prompt caching as the section 3.7 heading. Pick one form and note the other if you're citing it exactly. The prior file used the abstract form.

## Benchmark they used

It isn't a public benchmark. It's the authors' own synthetic workload set, and that limits every number below.

- Four workload classes, 10 synthetic samples each: WL1 edit-heavy, WL2 explanation-heavy, WL3 mixed chat in the setup section and general chat in the abstract, and WL4 RAG-heavy. The abstract and the setup section don't use the same WL3 label, which is another small naming inconsistency in the paper itself.
- Local model: Llama 3.2 3B, Q4_K_M quantisation, via Ollama.
- Cloud model: Gemma 3 4B, simulated locally via Ollama. It isn't a frontier model and it isn't remote, so don't read these savings as frontier savings.
- Metric: cloud tokens saved against a no-splitter baseline, where cloud tokens means input plus output. Local tokens aren't in that percentage.
- Reporting: mean of two runs, 10 samples per workload each. The paper itself gives wide run-to-run variation, plus or minus 2 to 7 percentage points for T1 to T4 and plus or minus 3 to 14 points for T5 to T7 in Table 1.
- Quality check: pairwise judging by the same Gemma 3 4B model. For T1 the baseline won 15 pairs against 5, with 17 of 40 inconclusive. For T1 plus T2 the baseline won 15 against 6, with 17 of 40 inconclusive. So the savings aren't shown to be quality-neutral.

## Reported savings, Table 1 singletons

Cloud token savings in percent, each tactic alone. Negative means the tactic increased cloud tokens. Columns are WL1 edit, WL2 explain, WL3 chat, WL4 RAG.

| Tactic | WL1 | WL2 | WL3 | WL4 |
| --- | --- | --- | --- | --- |
| T1 route | 29.2% | 68.8% | 58.9% | 38.0% |
| T2 compress | 22.4% | 19.3% | -2.6% | 18.9% |
| T3 cache | 9.6% | -1.0% | -3.8% | 2.4% |
| T4 draft | -35.0% | -40.5% | 12.6% | -31.1% |
| T5 diff | 5.1% | -3.4% | -4.4% | 39.3% |
| T6 intent | 5.0% | -5.5% | 0.3% | -1.7% |
| T7 batch | -1.3% | 6.4% | -1.7% | 7.0% |

One check against the prior file: it described T6 on RAG-heavy as costing 1.7 percent extra and T7 on chat as costing 1.7 percent extra, which matches the -1.7% cells above. It didn't misstate the signs.

## Reported savings, Table 2 combinations

Cloud token savings in percent, mean of two runs. The paper says individual runs varied by plus or minus 1 to 5 percentage points here.

| Subset | WL1 | WL2 | WL3 | WL4 |
| --- | --- | --- | --- | --- |
| T1+T3 | 33.7% | 70.4% | 57.4% | 36.2% |
| T1+T2 | 45.0% | 79.0% | 57.4% | 44.3% |
| T1+T2+T3 | 42.6% | 79.6% | 59.6% | 43.8% |
| all seven | 29.4% | 71.6% | 59.1% | 51.1% |

- Headline check: the abstract's 45 to 79 percent for T1 plus T2 matches the WL1 and WL2 cells, 45.0% and 79.0%. It doesn't cover WL3 or WL4, where the same pair saves 57.4% and 44.3%. Quote the range with its workloads attached.
- The abstract's 51 percent on RAG-heavy matches the all-seven WL4 cell, 51.1%.
- The full set underperforms T1 plus T2 on three of the four workloads. The paper blames T4, because the review prompt roughly triples cloud input tokens.

## Verdict

- Names, savings, and benchmark all check out against the primary PDF. The prior file's numbers don't need correction.
- Two naming flags to carry forward: T7 is worded two ways in the paper, and WL3 is called general chat in the abstract and mixed chat in the setup.
- The transfer flag is the big one. These are cloud token savings on 10 synthetic samples per workload, with a 3B local model in front of a locally simulated 4B cloud model, and a quality judge that preferred the baseline. They aren't pass rates, they aren't frontier numbers, and they don't price local tokens.
