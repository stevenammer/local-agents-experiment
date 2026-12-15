# Next leads 3: three more 2026 sources (queue 6, job 14)

Access date for everything opened: Dec 14, 2026. These three aren't repeats of NEXT_LEADS.md or NEXT_LEADS_2.md, which I checked by title before picking. For each one I opened the arXiv abstract page only. I didn't open the full PDF for any of them, so claims below are the abstract's claims, and anything the abstract doesn't state is UNVERIFIED. Denominators are given where the abstract gives them.

## 1. Pairing Matters: Performance, Failures, and Efficiency in Lightweight Coding Agents

- OPENED: abstract page, https://arxiv.org/abs/2610.32131 (accessed Dec 14, 2026). Submitted Oct 23, 2026, per that page.
- NOT OPENED: full paper, released records, and artifacts. I can't verify methods, prompts, or per pairing tables from the abstract.
- What it claims: six open source harnesses paired with three lightweight coding models across 100 SWE-bench Verified tasks, for 1,800 graded runs under common serving, metering, and grading. For the same model, resolution rates differ by up to 44 percentage points across harnesses, and harness rankings change across models. Charged tokens per resolved task vary by more than 20 fold even among model directed loop harnesses. The failure taxonomy covers 1,100 unsuccessful runs.
- Why it matters here: it's the cleanest warning that your result is a property of a model plus harness pairing, not the model alone. If you change mini-swe-agent settings mid experiment, you've changed the pairing, and comparisons across that change aren't clean. It also supports metering tokens per resolved task with failures included, which is close to your tokens per accepted change idea, though the exact definitions differ and I won't equate them without the full text.
- What it doesn't settle: whether your specific pairing is a good one, and whether single runs per pairing hide variance. The abstract doesn't state repeats, so run to run variance is UNVERIFIED from what I opened.

## 2. Schrodinger's Code Repository: Have LLMs Learned SWE-bench or Memorized It?

- OPENED: abstract page, https://arxiv.org/abs/2609.27891 (accessed Dec 14, 2026). Submitted Aug 21, 2026, per that page. The title uses an accented o in Schrodinger, which I'm spelling plainly here.
- NOT OPENED: full paper and its code and data. Effect sizes per model and per transformation level are UNVERIFIED from the abstract alone.
- What it claims: repository benchmarks built on popular open source repos suffer data leakage because those repos are repeatedly used in training, so strong scores may reflect memorized repository cues rather than robust reasoning. The authors propose dynamically instantiating the test repository at evaluation time, preserving executable behavior while eroding familiar cues through four levels: problem statement reconstruction, namespace remapping, intra file layout reordering, and functionality preserving code rewriting. On SWE-bench Verified and SWE-QA, removing familiar cues consistently degrades performance and substantially increases interaction costs, mostly through harder exploration and localization.
- Why it matters here: your tasks come from the owner's own repos, which cuts both ways. A private repo the model hasn't seen is cleaner than a famous public one, but a public sanitized experiment repo and public upstream history are exactly the leakage surface this paper warns about. It also gives you a cheap sanity check idea: if renaming and reshuffling a screening task destroys performance while the bug stays the same, familiarity was doing work you were crediting to reasoning.
- What it doesn't settle: whether your sealed tasks are contaminated. The abstract's models and benchmarks aren't your setup, and I won't transfer its effect size to your 14 tasks.

## 3. An Empirical Study of Harness Design for Coding Agents

- OPENED: abstract page, https://arxiv.org/abs/2609.20804?context=cs (accessed Dec 14, 2026). Submitted Sep 17, 2026, per that page.
- NOT OPENED: full paper. Per strategy numbers, model names beyond the count, and cost definitions are UNVERIFIED from the abstract.
- What it claims: a lightweight harness with a fixed execution loop, varying planning, action space, and context management, across four models on SWE-bench Verified and Terminal-Bench 2.1, with 176 matched settings spanning five context management strategies and four context window budgets. Context management gets more valuable as the budget tightens, mostly by preventing overflow failures. Staging rule based elision before LLM based summarization gives the strongest overall efficiency among their strategies. Planning shifts from an accuracy scaffold for weaker models to a cost saver for stronger ones. Predefined tools help models with weaker bash proficiency, while bash capable models can run bash only at substantially lower cost, especially on command line centric tasks.
- Why it matters here: it speaks directly to your overflow problem and your bash only harness. If your model is bash capable, this says you may not need predefined search tools, which argues for testing instruction and wrapper options before building a tool interface. If it isn't, predefined tools are the lever with evidence behind it. It also says context handling should be judged first on overflow prevention, not elegance, which matches your 65,536 token wall.
- What it doesn't settle: which side of the bash proficiency line Qwen3.6-35B-A3B sits on in your harness. That's measurable from your own trajectories, and no abstract can answer it for you.

## What I'd do with these three

Read Pairing Matters first, because it frames how to report your own result honestly. Read the harness design study second, because it bears on decisions you're about to make about context and search. Keep Schrodinger's Code Repository as the contamination check you run before you claim the sealed result means what you hope it means. And don't cite any of the three beyond their abstracts until someone has opened the full text. An abstract is a claim about a paper, not the paper.
