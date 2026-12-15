# Context overflow options for a 65,536 token window

Date accessed for every opened page below: Dec 14, 2026. Your setup, as given to me: mini-swe-agent driving a local Qwen3.6-35B-A3B class model served by llama.cpp on free T4 GPUs, with a 65,536 token context window, and two tasks that overflowed that window mid-run. I didn't run any of this, so every change below is UNTESTED on your setup. Where a claim comes from an opened source I cite it; where it's my reasoning I say so. I haven't invented benchmark numbers, and the only arithmetic here shows its assumptions.

## First, a free diagnostic before you change anything

This is reasoning, not a sourced fact, but it's the cheapest step on this page and it decides which option you actually need. Open the trajectories from the two overflowed runs and look at where the tokens went. You're distinguishing three different diseases that all present as "overflow":

- A few giant observations (whole files catted, huge test output, a giant grep). The fix is truncation and output discipline, options 1 and 2.
- Steady growth from many medium observations over many steps. Truncation helps less; you need a bigger window, fewer steps, or condensing, options 3 to 5.
- The model's own output ballooning, for example long thinking traces that get kept in history. The fix is an output cap or thinking control, option 2's second half.

MINI_METER_HOWTO.md already established that the trajectory stores the full message list, so you can measure message sizes from the file you already have. Ten minutes there saves you testing the wrong fix. One related fact I did verify today: the LiteLLM model class lists `ContextWindowExceededError` among its abort exceptions, meaning that class of error isn't retried [1]. So an overflow isn't a hiccup the harness rides out; it's the end of the run, which matches what you saw. What exit status that produces in your runner is NOT OPENED here.

## Option 1: Tighten observation truncation in the template

What it changes: the default `model.observation_template` already truncates. In the config example in the YAML docs, output under 10,000 characters goes in whole; at or over that, the model gets the first 5,000 characters, the last 5,000, an `elided_chars` count, and a warning [2]. Note those are characters, not tokens, and the template lives under `model:`, not `agent:` [2]. The LiteLLM model class's own built-in default template, by contrast, doesn't truncate at all; it drops the full output in [1]. So whether you're protected at all depends on which template your config actually carries. Check that first. If your config lost the truncating template somewhere along the way, restoring it is the whole fix and it's free.

If you do have it, tighten it: 4,000 characters total, 2,000 head and 2,000 tail, is my suggested starting point. That's a recommendation, not a sourced value.

Expected benefit: every big observation shrinks by 6,000 characters compared with the default cap. If you assume roughly 4 characters per token, which is a rough English-text heuristic and UNVERIFIED for code and logs, that's on the order of 1,500 tokens saved per capped observation. Treat that number as a planning estimate with its assumption showing, not a measurement. Over a run with ten capped observations, the same assumption gives roughly 15,000 tokens, which is a meaningful slice of a 65,536 window. If your overflow was instead steady growth with no capped observations, this option buys you almost nothing, which is what the diagnostic above tells you.

Cost and risk: the model sees less of each big output, so it may need extra steps to view the middle of a file in slices, and extra steps also cost context. There's a real chance of a wash on tasks where the elided middle contained the answer. No speed or memory cost; if anything, shorter prompts process faster, though I haven't measured that on your setup.

How to test cheaply: change only the three numbers in the template (threshold, head, tail), rerun one of the two overflowed tasks with everything else identical, and compare. It worked if the run gets materially further (more steps before overflow, or finishes) without the model visibly flailing for content it can't see. It didn't work if it overflows at about the same step, which tells you the growth wasn't coming from capped observations.

## Option 2: Smaller tool output by instruction, plus an output cap

What it changes: two halves. First, tell the model in `agent.instance_template` to produce small output: view files with line ranges, pipe through `head` or `tail`, use selective grep patterns, redirect big output to a file and search the file. That advice is lifted from the warning text in the docs' own long-observation example, which suggests exactly those moves [2], so the harness authors clearly expect the model to cooperate. The default config also already sets `PAGER: cat`, `TQDM_DISABLE: '1'`, and friends under `environment.env` to keep progress bars and pagers out of observations [2]; confirm your config kept those. Second, cap the model's own output per call. The channel for that is `model.model_kwargs`, which the local models docs say is passed directly to `litellm.completion` [1]. The specific key name for an output cap inside `model_kwargs` is NOT OPENED in what I read today, so I'm not printing one for you to copy blind. Check your LiteLLM version's accepted parameters, or your existing config if it already sets one.

Expected benefit: prevention rather than cure. Output that never gets produced never needs truncating, and the model keeps the parts it chose rather than a mechanical head and tail. For the thinking-trace version of the problem, an output cap is the only option on this page that directly bounds per-step growth from the model side.

Cost and risk: instruction-following is probabilistic. A local model will sometimes cat the whole file anyway, which is why this pairs with option 1 instead of replacing it. An output cap set too low truncates thinking before any action appears, and you burn steps on format errors; TUNING_NOTES.md flagged the same tradeoff, and the default `format_error_template` even has a branch for exactly that cutoff case [2]. Implementation effort is minutes for the template sentence, plus whatever verifying the cap key takes.

How to test cheaply: add the instruction sentence only, rerun an overflowed task, and count capped observations and steps to overflow against your baseline. If capped observations drop but overflow doesn't move, your problem isn't tool output size and you should stop polishing this option.

## Option 3: Quantize the KV cache and spend the savings on a bigger window

What it changes: llama.cpp takes `-ctk` / `--cache-type-k` and `-ctv` / `--cache-type-v`, each defaulting to `f16`, with allowed values including `q8_0` and `q4_0` [3]. It also takes `-fa` / `--flash-attn` with values `on`, `off`, or `auto`, defaulting to `auto` [3]. TUNING_NOTES.md, from your earlier queue, already covered this ground: quantized KV is a memory feature, not a speed feature, an 8-bit cache uses about half the memory of the 16-bit default, and a quantized V cache needs flash attention. I'm not re-deriving those claims here; that file is the record, and the flag spellings above are re-verified today in the server README mirror I opened [3]. Note that mirror is a third-party copy of the llama.cpp server README, not the ggml-org repository itself, which is NOT OPENED for this job. The spellings match what TUNING_NOTES.md used, but check `--help` on your actual binary before you rely on them.

The crucial point for your problem: KV quantization by itself does nothing for overflow. At the same `-c 65536`, the window is the same size; you've just freed VRAM. It only helps if you spend the freed memory on a larger `-c`, for example 98,304 or 131,072, or on keeping more of the model on the GPU. Whether either fits on a T4 alongside your current offload settings is UNVERIFIED here and depends on numbers I don't have for your exact build. BUILD_AND_RUN_NOTES.md has sizing arithmetic for this model class on 16 GB cards, including a KV cache estimate, but it wasn't T4-specific and I won't stretch it into a promise.

Expected benefit: if the bigger window fits, it's the most direct fix on this page. The task gets room instead of discipline. How much room you need depends on how far past 65,536 those two runs wanted to go, which the trajectory diagnostic can estimate.

Cost and risk: some precision loss in the cache, quality effect on your tasks UNVERIFIED, plus conversion compute on every token per TUNING_NOTES.md. A bigger window also means longer prompts get processed every step, so late-run steps get slower even if generation speed holds. And there's a subtle trap: a bigger window can just let a looping agent loop longer before dying, which is why the step and wall limits in STEP_LIMIT_AND_TIMEOUT.md should land alongside this, not after.

How to test cheaply: one server restart with `--cache-type-k q8_0 --cache-type-v q8_0 -fa on` and a raised `-c`, everything else identical, then rerun an overflowed task. It worked if the server starts without out-of-memory errors, the run passes the step where it previously overflowed, and output quality doesn't visibly degrade. Watch VRAM at peak, not at startup, per the earlier tuning notes.

## Option 4: Bigger window paid for with fewer GPU layers

What it changes: raise `-c` / `--ctx-size` (verified spelling and meaning: "size of the prompt context", default `0` meaning loaded from the model [3]) and pay for the extra KV cache by moving work to the CPU. For this model class you have two levers, both verified in the README mirror: `-ngl` / `--n-gpu-layers`, the maximum number of layers stored in VRAM, taking a number, `auto`, or `all` [3]; and `-ncmoe` / `--n-cpu-moe N`, which keeps the MoE weights of the first N layers in the CPU [3]. TUNING_NOTES.md argued for preferring `--n-cpu-moe` over lowering `-ngl`, because lowering `-ngl` sends whole layers including attention to the CPU. That reasoning is from your earlier file, not re-verified today, but it's consistent with what the flags do.

Expected benefit: same as option 3, a genuinely bigger window, but paid for in speed instead of cache precision. The two options compose: quantized KV plus a bit more CPU offload might reach a window neither reaches alone.

Cost and risk: speed, potentially a lot of it. Every layer or expert set moved to CPU is on the critical path for every token, and on a free T4 host the CPU side is usually nothing special, though your exact host specs are UNVERIFIED here. Slower steps also mean your wall time limit binds sooner in step terms, so a run can trade "died of overflow" for "died of wall time" and solve nothing. There's also a ceiling question I can't answer from opened sources today: the model's native context length. BUILD_AND_RUN_NOTES.md reported a model card claim of 262,144 tokens from a third-party repository, with the official card NOT OPENED. If that claim is right, 131,072 is within the trained range; if it isn't, quality past the trained range is anyone's guess. Don't plan around 262,144 until someone opens the official card.

How to test cheaply: raise `-c` one step (65,536 to 98,304), raise `--n-cpu-moe` by a few layers to compensate, and time ten steps of a real task against your current config. You're measuring the exchange rate between window and speed on your actual host. If step time doubles, this option is probably a dead end for interactive work and only worth it for unattended batch runs.

## Option 5: Context condensing (summarize or drop old history)

What it changes: instead of letting the message list grow forever, something periodically compresses it: summarizing old turns, dropping old observations, or restarting the agent with a handoff summary. Here's the honest grounding: I found no built-in condensing feature in the sources I opened. `AgentConfig` in the default agent source has templates, the three limits, format error tolerance, and an output path, and no condensing key [4]. The message list is simply appended to and sent in full each query [4]. So this option means writing code: a subclass or a wrapper that rewrites history, or a manual restart-with-summary workflow. That's reasoning from the opened source, and a feature could exist elsewhere in the package that I didn't open, so the precise claim is "no condensing key in `AgentConfig`", not "condensing is impossible".

Expected benefit: in principle the largest. It's the only option that lets a run go arbitrarily long in a fixed window, rather than buying a bigger window or slowing the growth.

Cost and risk: the highest on this page. Implementation effort is real, the summary can drop the one detail the task hinged on, and rewriting history invalidates any prefix caching your server was doing, so the step after a condense pays full prompt processing. That caching point is reasoning, not a sourced claim about your server config. There's also a debugging cost: when a condensed run fails, you can't tell whether the model failed or the summary lied to it.

How to test cheaply: don't build the automatic version first. Take one overflowed task, write the handoff summary yourself from its trajectory, start a fresh run with that summary in the task text, and see if it finishes. That tests whether the task is even condensable before you spend an evening automating it. If a hand-written summary doesn't get it done, an automatic one won't either.

## Ranked recommendation

1. Option 1, tighten truncation, after confirming your config actually has the truncating template. Minutes of work, no server restart, directly cuts the biggest growth source if that's your disease.
2. Option 2, output discipline in the instance template, plus verifying an output cap key. Also minutes, and it prevents what option 1 cures. Do both in the same test run only if you don't care which one worked; if you want to learn something, test option 1 alone first.
3. Option 3, q8_0 KV cache spent on a bigger `-c`. One server restart, moderate risk, direct room.
4. Option 4, bigger window paid for with CPU offload. Works in principle, costs the thing a T4 setup has least of, which is speed.
5. Option 5, condensing. Last, because it's a code project with failure modes you can't easily debug, and the cheaper options may make it unnecessary.

## The single cheapest first test

Do the trajectory diagnostic first because it's free, then this: set the observation template threshold to 4,000 characters with 2,000 head and 2,000 tail, change nothing else, and rerun whichever overflowed task got further. You'll know it worked if the run either finishes or survives clearly more steps before overflowing than it did before, with the step count as your denominator. You'll know it didn't work, which is also useful, if it overflows at roughly the same step: that means your growth is steady accumulation or model output, and you should skip straight to option 3 rather than tightening the template further.

## Flags and unverified items

- NOT OPENED: the official ggml-org llama.cpp repository (flag spellings come from a third-party README mirror [3] plus your earlier TUNING_NOTES.md), the official Qwen model card and its native context claim, the specific `model_kwargs` key for an output cap, and any condensing feature outside `AgentConfig`.
- UNVERIFIED: all quality, speed, and fit claims on your T4 hosts; the characters-per-token estimate in option 1, which is an assumption I labeled rather than a measurement; and whether 98,304 or 131,072 fits alongside your current offload settings.
- Nothing here contradicts MINI_METER_HOWTO.md. One connection worth noting: that file established there's no token count variable available to templates, so the model can't see its own context usage in the meter line. If you want the model to pace itself against the window, that still needs the code patch sketched there.

## Sources opened

All accessed Dec 14, 2026.

1. Local models docs, including the embedded LiteLLM model class, its abort exceptions, its default observation template, and `model_kwargs` handling. https://mini-swe-agent.com/latest/models/local_models/
2. YAML configuration docs, default config example with the truncating `model.observation_template`, `environment.env` settings, and the long-observation guidance. https://mini-swe-agent.com/latest/advanced/yaml_configuration/
3. llama.cpp server README, third-party mirror, common params table: `-c` / `--ctx-size`, `-ctk` / `--cache-type-k`, `-ctv` / `--cache-type-v`, `-fa` / `--flash-attn`, `-ngl` / `--n-gpu-layers`, `-ncmoe` / `--n-cpu-moe`. https://git.pvlb.dev/ml-lab/llama.cpp/src/commit/dea1523043e484c6dcfaf9fc8e3495f389840f98/tools/server/README.md
4. Default agent source on GitHub main, `AgentConfig` fields and the append-only message loop. https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py

Prior files relied on, read today but not re-verified against their sources: ~/workspace/night-queue2/out/MINI_METER_HOWTO.md, ~/workspace/night-queue2/out/BUILD_AND_RUN_NOTES.md, ~/workspace/night-queue/out/TUNING_NOTES.md.
