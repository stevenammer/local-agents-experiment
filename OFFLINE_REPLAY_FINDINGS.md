# Offline replay findings (Dec 15, 2026)

Free, local, no model calls. Source: 124 trajectories from the Kaggle batches; 108 pair with a patch file by name. These are would-fire counts for candidate rules, not measured effects. "Non-empty patch" is not "correct patch".

| Rule | Would fire | Of those, ended with a non-empty patch |
|---|---|---|
| (b) no definite edit by step 15 | 94 of 106 eligible runs | 59 |
| (c) context at 0.7 of the run's own window with no definite edit yet | 30 of 96 runs | 13 (and 17 of the 37 empty-patch runs) |
| (d) 3 identical commands in a row, whitespace stripped | 2 of 124 | 2 |

First-edit step, 81 runs with a definite edit: min 5, p25 17, median 25, p75 34, p90 43, max 67. A step-15 deadline sits near the 17th percentile, so it would nudge most runs that do edit; a deadline near step 30 to 35 is the safer setting.

Context windows (llama.cpp `-c`) varied by batch: 65536 for most, 98304 for one, 131072 for three. A single fraction threshold is only meaningful per window.

Caveats: "no definite edit yet" stands in for an empty diff and is not the same thing. The detector's edit patterns are heuristics. Only a live arm can show the effect of any rule.
