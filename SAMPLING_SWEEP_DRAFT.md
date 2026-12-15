# Sampling sweep draft

**DRAFT, not frozen.** Don't run this as a preregistration and don't cite it as one. It becomes a preregistration only when a human reviews it, fills in the blanks marked below, and freezes it before any sweep run starts. I haven't tested any of these settings.

Sources: NOT OPENED. I didn't open a model card or any external source for sampling guidance, and I'm not citing one. Every number below is a draft choice for a human to accept, change, or replace, not a recommendation and not a claim about what's optimal. In particular, I don't know the current default temperature or top-p from the docs I read (doc 25, doc 26, doc 27), so the current default is a blank to fill in from the actual server config, and it's UNVERIFIED until somebody reads that config.

## Draft question

On the 6 screening tasks, does changing temperature or top-p change vault passes enough to justify changing the default, or does it only change steps, tokens, and wall time?

## Draft arms

Four arms, each changing one thing from the recorded default, so an effect can be attributed to one knob instead of two:

- **S0, current default:** temperature and top-p exactly as run today. Blank to fill in before freezing: T_default = ____, top_p_default = ____, plus top-k, min-p, penalties, seed handling, and thinking mode, all recorded in full.
- **S1, cooler:** temperature set to a draft value of 0.2, top-p held at the default.
- **S2, warmer:** temperature set to a draft value of 1.0, top-p held at the default.
- **S3, top-p change:** top-p set to a draft value of 0.9, temperature held at the default.

If a draft value turns out to equal the default, that arm is a duplicate and gets dropped or replaced before freezing, not after seeing results. The draft values 0.2, 1.0, and 0.9 are placeholders chosen to be clearly separated from each other; they aren't grounded in any source I opened.

## Draft number of runs

- Tasks: the 6 screening tasks only. Sealed tasks aren't touched for a sampling sweep.
- Repeats: draft choice is 2 repeats per task per arm, because a single run per task can't separate sampling luck from a real effect, and sampling is the thing being varied.
- Total: 4 arms x 6 tasks x 2 repeats = 48 task runs. I don't have a measured minutes-per-run figure from the docs I read, so total GPU time is 48 times whatever a run actually takes, and that's UNVERIFIED until somebody multiplies by a measured number. If 48 runs is too much, cut arms or repeats before freezing. Cutting after seeing partial results would bias the sweep.
- Order: interleave arms across the batch so a slow host or a bad night doesn't land on one arm only. Record lane, build, model file, context size, and server flags for every run.

## Held fixed

Same model file and quant, same llama.cpp build, same server flags except the one sampling value an arm changes, same context size, same harness and config (including step limit and timeouts), same system prompt, same thinking mode, same task text, and the same vault scoring on the laptop. Seeds: either fix the seed per repeat and record it, or state that seeds are random and record the ones used. Don't mix the two without saying so, because seed handling interacts with exactly the variance this sweep is trying to measure.

## Outcome that would change the default

Draft rule, to be confirmed or replaced before freezing: change the default only if one arm beats S0 by at least 3 vault passes out of its 12 task runs (6 tasks x 2 repeats) and doesn't overflow context more often than S0. Anything smaller is within the noise a 6 task set produces, and a 1 or 2 pass swing shouldn't move a default. If all arms land within that band, keep S0 and report steps, local tokens, wall time, and empty patches as secondary outcomes. Don't pick a winner from a secondary metric that wasn't named in advance, and don't rerun a losing arm extra times hoping it recovers. If an arm wins on passes but burns far more steps or time, that's a trade for a human to decide with both numbers shown, not an automatic change.

## Known weaknesses of this draft

- Six tasks is too few to detect a small sampling effect. This sweep can catch a large effect or rule out a disaster; it can't prove two settings are equivalent, and "no clear difference" is a valid, reportable outcome.
- Two repeats is a compromise between variance and GPU budget, not a power calculation. I haven't done one, and I won't invent the inputs it would need.
- Temperature and top-p are varied one at a time, so any interaction between them is invisible here. If that interaction matters, it needs its own frozen design, not an ad hoc extra arm mid-sweep.
- Results on screening tasks don't automatically transfer to the sealed set. That's the point of keeping the sealed set sealed.
