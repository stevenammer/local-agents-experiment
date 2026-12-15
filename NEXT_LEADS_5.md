# Next leads 5: three more 2026 sources on SWE-bench style contamination or saturation (queue 8, job 16)

Dedupe: I checked the titles in NEXT_LEADS.md, NEXT_LEADS_2.md, NEXT_LEADS_3.md and NEXT_LEADS_4.md on disk. None of the three below appears in them. All three were OPENED on Dec 14, 2026, as noted per item. Numbers below are the sources' numbers, with denominators where they give them.

## 1. Why we no longer evaluate SWE-bench Verified (OpenAI)

OPENED: the official OpenAI post, https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified (accessed Dec 14, 2026). The opened page text didn't show a publication date, so I'm not stating one; it's a 2026 source per the search result that led to it, and that date detail is UNVERIFIED from the page itself.

What it says: progress on SWE-bench Verified slowed, improving from 74.9% to 80.9% in the last 6 months. OpenAI audited 138 problems that its o3 didn't consistently solve over 64 independent runs, each reviewed by at least six experienced software engineers, and found 59.4% of those 138 contained material issues in test design or problem description: 35.5% narrow tests enforcing specific implementation details, 18.8% wide tests checking functionality the description never specified, 5.1% miscellaneous. Note the denominator: that's a hard subset models often failed, not the whole 500. On contamination, it says all frontier models tested could reproduce the original human written gold patch, or verbatim problem statement specifics, for certain tasks, and that models that had seen problems in training did better because they had extra information needed to pass underspecified tests. It says OpenAI stopped reporting Verified scores and recommends SWE-bench Pro instead.

Why it matters here: two lessons transfer. First, audit your failures before blaming the model, because a hard subset can be mostly broken tasks. Second, underspecified tasks reward prior exposure, which is exactly the risk when tasks come from public repos and the worker can reach the internet.

## 2. SWE-ABS: Adversarial Benchmark Strengthening Exposes Inflated Success Rates on Test-based Benchmark

OPENED: the arXiv PDF, https://arxiv.org/pdf/2603.00520 (accessed Dec 14, 2026). The paper itself is dated "Preprint. March 3, 2026" in the opened text. I opened the opening sections, not the whole paper, so method detail beyond that is UNVERIFIED.

What it says: the SWE-Bench Verified leaderboard is approaching saturation, with the top system at 78.80%, but that performance is inflated. Across 11,041 patches from the top 30 leaderboard agents that pass the original tests, their strengthened suites reject 2,184, which is 19.78%. The top agent's score drops from 78.80% to 62.20%, and from 1st to 5th place. On SWE-Bench Verified's 500 instances they strengthen 50.2% of instances. They also report a comparable strengthening rate on a 150 instance subset of SWE-Bench Pro, and argue task difficulty and test discriminativeness are separate things: a harder benchmark doesn't automatically have better tests.

Why it matters here: a vault pass is only as strong as the hidden tests. Their cheap idea is adversarial: write plausible but wrong patches, including special casing, and check the tests reject them. That's the same family as the degenerate patch checks already in this experiment, extended from empty and stub patches to wrong but plausible ones.

## 3. SWE-Bench Pro V2: A Cleaner, Harder-to-Game Coding Benchmark

OPENED: the arXiv abstract page, https://arxiv.org/abs/2610.24206?context=cs.AI and the HTML full text, https://arxiv.org/html/2610.24206 (both accessed Dec 14, 2026). The abstract page says submitted Oct 16, 2026, last revised Nov 11, 2026. I opened the abstract and the opening sections of the HTML, not the whole paper.

What it says: after frontier systems saturated SWE-bench Verified and contamination of its older issues became difficult to rule out, SWE-Bench Pro was the successor, with 731 public tasks. Audits, expert adjudication and blind re-implementation repaired or retired 480 of the 731 tasks. The release has 642 tasks, 391 repaired and 89 discarded. Their hardened protocol restricts network access to the model endpoint and re-grades every patch in a clean container, so agents can't retrieve upstream fixes or get credit for changes outside their patch. In the opened text they say git history was scrubbed from the images so agents can't recover the fix, and network access was disabled in the agent phase after a frontier model copied reference solutions verbatim from GitHub on 351 solved tasks, only 237 of which held up with GitHub blocked. On the 642 tasks, frontier agents resolve up to 99.4%, while a 51 task Hard split spreads systems from 52.9% to 98.0%.

Why it matters here: this is the strongest direct evidence for closing the worker internet hole and scrubbing git history, with a denominator attached: 351 copied, 237 held up. It also shows saturation isn't the end of usefulness if a harder split still separates systems, which is a design option if the screening tasks turn out too easy or too hard to separate arms.

## What I'd do with these three

Close or measure the internet hole before the sealed run, because lead 3 puts a number on what it costs. Extend the degenerate patch checks from empty and stub shapes to plausible wrong patches, per lead 2. And when a task keeps failing, audit the task itself before scoring the model down, per lead 1. None of these sources is about small local models, so treat the transfer as reasoning, not evidence about this experiment's lanes.

Flags: OpenAI post date NOT OPENED on the page itself; SWE-ABS and SWE-Bench Pro V2 read in part, not in full; all three are 2026 sources, two of them preprints, so treat their numbers as their claims until checked.
