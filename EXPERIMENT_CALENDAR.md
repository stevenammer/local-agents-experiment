# Experiment calendar, two weeks (queue 6, job 13)

OPENED: ~/workspace/night-queue5/out/RISK_REGISTER.md item 10 and the full register, plus doc28 jobs 9 to 14. NOT OPENED: docs 01 to 27 in original form for this job.

This answers risk register item 10, which says track sprawl exceeds the operator budget and asks for one table listing every planned run for two weeks with session, GPU, and owner minute costs, totaled against the caps, with whatever doesn't fit shelved by name. I read item 10 in full, plus the rest of the risk register, because the planned runs are scattered across its cheapest tests. I didn't read docs 01 to 28 in original form for this job, so this calendar only covers runs named in the risk register and queue 6. If a track isn't named there, it isn't in this table, and that gap is UNVERIFIED rather than proof nothing else is planned.

The hard truth up front: almost every cost cell is UNVERIFIED. Nobody in what I read has stated GPU hours per batch, frontier sessions per run, owner minutes per run, or the caps themselves. I won't invent those numbers to make the table look finished. Task counts are stated where the register states them. Everything else waits on measurement, and the first week's real job is to produce those measurements.

## The table

Order is a proposal, not an approved schedule. It puts cheap paper tests and instrument checks before anything that spends quota, and it keeps the sealed 14 last. Days are relative because no start date was given.

| When | Run | Tasks | GPU hours | Frontier sessions | Owner minutes | Why it's there |
| --- | --- | --- | --- | --- | --- | --- |
| Week 1, day 1 | Power table and win rule tabulation, paper only | 0 | 0, no runs | UNVERIFIED | UNVERIFIED | Risk 1 cheapest test. Decides whether can't tell goes in the report template before any sealed run. |
| Week 1, day 1 | Repo concentration reanalysis, paper only | 0 | 0, no runs | UNVERIFIED | UNVERIFIED | Risk 2 cheapest test. Recompute the win rule without the dominant repo. |
| Week 1, day 2 | Trajectory grep for network commands, plus egress check on saved runs | UNVERIFIED | 0 if trajectories already exist, else UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 3. If the worker can fetch the fix, everything else is contaminated. |
| Week 1, day 2 | Overflow trajectory inspection | 2 overflowed runs | 0, reading saved files | UNVERIFIED | UNVERIFIED | Risk 12. Decides whether truncation is the right lever. |
| Week 1, day 3 | Prebuilt binary smoke kernel, one line generation | 1 smoke task | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 13. Proves or kills the compile saving. |
| Week 1, day 3 | Planted edit check on one screening task | 1 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 11. Proves the patch filing path end to end. |
| Week 1, day 4 | Frozen harness rerun, one known pass and one known fail | 2 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 6. If either flips, earlier screening numbers are instrument debugging. |
| Week 1, day 5 | Full 6 task screening batch, clocked submission to last receipt | 6 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 7 and 8. This is the run that finally prices a batch in quota, queue time, and owner minutes. |
| Week 2, day 1 | Spec fed arm A control | 2 screening tasks | 0 local GPU, frontier only | UNVERIFIED, at least the 2 task sessions | UNVERIFIED | Risk 4. Tests whether the spec, not the local model, saves the tokens. |
| Week 2, day 2 | Vault special case patches, needs source files supplied | 6 screening tasks | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 5. Blocked until the owner supplies the entries, so it can't be scheduled firmly. |
| Week 2, day 3 | One change screening batch, pick exactly one lever | 6 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Truncation, limits, search help, prompt variant, or sampling. One only, or the result teaches nothing. |
| Week 2, day 4 | Repeat screening batch for variance, if repeats aren't already in hand | 6 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 14. Paired table, discordant count, no best repeat picking. |
| Week 2, day 5 | Sealed run | 14 | UNVERIFIED | UNVERIFIED | UNVERIFIED | Only after freeze, egress, vault, and can't tell wording are settled. |
| Shelved by name | Longitudinal track, 5 changes per arm | 5 per arm, arm count UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | Risk 9 says it may be a diary, not an experiment. It doesn't fit until the main path is priced. |
| Shelved by name | Context track and extensions | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | Named in risk 10 as sprawl. No run list or costs in what I read. |
| Shelved by name | Public folder work and nightly runs beyond the queue | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | Same budget, no numbers. Shelve until caps exist. |

## Totals, honestly

I can't total this table. GPU hours per batch, frontier sessions per run, owner minutes per run, weekly GPU quota in usable hours, and the owner's minute cap are all UNVERIFIED in what I read. A total built on guessed cells would be worse than no total, because it would look like a budget. The day 5 screening batch in week 1 is the measurement that turns the GPU and owner columns from UNVERIFIED into numbers. Until it's run and clocked, the only honest total is a count of runs: 13 scheduled items plus 3 shelved tracks, and even that count only covers what the register names.

## What has to happen before this calendar means anything

1. The owner states the caps: GPU hours per week he's willing to spend, frontier sessions per week, and owner minutes per week. Risk 10 says main path first has no number behind it, and this calendar can't supply that number for him.
2. The week 1 screening batch gets clocked end to end, queue included, with sessions and owner minutes logged beside tokens. That's risk 7 and risk 8 in one run.
3. Every later run records the same three costs in its receipt, so the next version of this table has measured cells instead of UNVERIFIED ones.
4. Anything that doesn't fit the caps gets shelved by name in writing, starting with the three already shelved above. Shelving silently is how sprawl wins.

If the caps turn out to fit only the main path, that's not a failure of the calendar. That's the calendar doing the job risk 10 asked for.
