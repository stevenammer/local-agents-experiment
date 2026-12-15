# llama.cpp CPU inference for a 9B on a laptop (queue 8, job 11)

Official docs only. I didn't run a 9B on a laptop for this job, and
the assignment doesn't name the exact 9B model, its quant, or the
laptop's CPU and RAM. So flag meanings and defaults below are from
opened official text, and every speed or fit claim for your machine
is UNVERIFIED. I haven't invented a tokens per second number.

## Sources

- OPENED: official server README at build b11781,
  https://github.com/ggml-org/llama.cpp/blob/b11781/tools/server/README.md
  (accessed Dec 14, 2026). Every flag below is from this page.
- OPENED: official main README at build b11781,
  https://github.com/ggml-org/llama.cpp/blob/b11781/README.md
  (accessed Dec 14, 2026). It lists CPU support such as AVX, AVX2,
  AVX512, and AMX on x86, and ARM NEON on Apple silicon. It doesn't
  document the server flags.
- OPENED: ~/workspace/night-queue5/out/LLAMA_SERVER_FLAGS.md, the
  earlier verified flags file at the same build. This file agrees
  with it and adds the CPU specific flags it didn't cover.
- NOT OPENED: mirrors of the server README that search returned. They
  don't count here, and at least one mirror disagreed with the
  official page on defaults, which is why mirrors don't count.
- NOT OPENED: any model card for a specific 9B, and any benchmark of
  a 9B on a laptop. Fit and speed for a named model stay UNVERIFIED
  until someone opens that card and runs that machine.

Record your own build tag next to any flag you rely on. Defaults move
between builds, and if your binary's help disagrees with this page,
your binary wins.

## Threads

- `-t, --threads N`: number of CPU threads to use during generation,
  default -1. The official text doesn't say what -1 resolves to on a
  given laptop, so don't assume it means every core or only physical
  cores. That's UNVERIFIED from the opened text.
- `-tb, --threads-batch N`: threads for batch and prompt processing,
  default same as --threads. Prompt processing and generation are
  different phases, so they can be tuned separately. Which values
  help on your laptop is a sweep, not a doc lookup. More threads
  isn't automatically faster once cores are saturated or throttling,
  and that's reasoning, not a measured result here.
- `--cpu-mask`, `--cpu-range`, and `--cpu-strict` exist for pinning
  threads to chosen CPUs, with batch variants. The official text
  gives spellings and defaults, not laptop guidance. UNTESTED here.
- `--threads-http N` is separate: threads for HTTP requests, default
  -1. It isn't inference threads, and raising it won't speed up
  generation. That's a reading of the official one line meaning.

## Batch sizes

- `-b, --batch-size N`: logical maximum batch size, default 2048.
- `-ub, --ubatch-size N`: physical maximum batch size, default 512.

For a single agent talking to a local server, batch size mostly
shapes how prompt processing is chunked. It doesn't create parallel
agents. Whether raising or lowering either value helps a 9B on your
laptop is UNVERIFIED and UNTESTED here, and the official text gives
no laptop value. Don't copy a GPU batch setting onto CPU and expect
the same effect.

Related: `-np, --parallel N` sets the number of server slots,
default -1, and -1 means auto at this build. How context is divided
across slots isn't stated in the text I opened, so that's UNVERIFIED.
DRAFT suggestion, UNTESTED: for one agent on a laptop, pinning
--parallel 1 removes one ambiguity about slots competing for CPU and
context. It isn't a verified speedup.

## mmap and loading

At b11781 the official spelling is load mode, not a bare mmap flag:

- `-lm, --load-mode MODE`, default auto. Auto means mmap unless a
  device doesn't support it. The other modes are none, mmap, mlock,
  mmap+mlock, and dio where DirectIO is available.
- The official text says disabling mmap means slower load but may
  reduce pageouts if mlock isn't used. Mlock forces the system to
  keep the model in RAM rather than swapping or compressing it.
- `--lazy-mode` can read certain tensors from disk on demand and
  requires mmap, default auto. Whether it matters for a 9B is
  UNVERIFIED here.

What that means on a laptop, as reasoning rather than measurement:
mmap lets the operating system page model weights in as needed,
which helps when RAM is tight but can turn into disk waits if the
working set doesn't fit. Mlock avoids swap and compression at the
cost of pinning that RAM for everything else you run. Neither mode
changes the model's math. If the laptop is swapping during
generation, no thread or batch setting fixes that, and the honest
levers are a smaller quant, a smaller context, or more RAM. Quant
sizes for a specific 9B are UNVERIFIED here because no model card
was opened.

## Context

- `-c, --ctx-size N`: size of the prompt context, default 0, and 0
  means loaded from the model. Leaving it unset isn't a small safe
  context. It's the model value, whatever that is.
- A bigger context costs memory for the KV cache and makes long
  prompts slower to process. The opened text doesn't give a KV bytes
  per token figure for your 9B, so I won't compute one. That's
  UNVERIFIED until the model's layer and head counts are opened.
- `-ctk` and `-ctv` set KV cache data types, default f16, with
  quantized options listed at this build. Whether a quantized KV
  type is faster or accurate enough on CPU for your model is
  UNTESTED here.
- `-n, --n-predict N`: tokens to predict, default -1, and -1 means
  infinity. That's a cap on all output, reasoning included, not a
  reasoning only cap.

For an agent loop, context has to hold the system prompt, the task,
every observation, and the model's own output. Setting context too
small doesn't make the model concise. It makes runs die of overflow
or truncation, which the failure taxonomy counts separately from
wrong patches.

## What changes the reasoning cap problem

On CPU the reasoning cap problem is mostly a wall time problem.
Every reasoning token costs the same generation time as an answer
token, and a laptop generates slowly, so an uncapped thinker can
spend the whole run thinking and never issue a command. That's
reasoning from the setup, not a measured rate.

The official switches at b11781, and what each one actually does:

- `-rea, --reasoning [on|off|auto]`: use reasoning or thinking in
  the chat, default auto, and auto detects from the template. Off is
  the bluntest lever. Whether your 9B's template honors it is
  UNVERIFIED until token counts prove it.
- `--reasoning-budget N`: token budget for thinking. -1 is
  unrestricted and the default, 0 is immediate end, and a positive N
  is a token budget. This is the cap that bounds worst case thinking
  time without turning thinking off entirely.
- `--reasoning-budget-message MESSAGE`: a message injected before
  the end of thinking tag when the budget runs out, default none.
  It gives the model a chance to land instead of being cut off mid
  thought. Whether it improves the next command is UNTESTED here.
- `--reasoning-effort LEVEL`: an effort level passed to the chat
  template, default keeps the template default. What a given level
  does depends on the template, so its effect on your 9B is
  UNVERIFIED.
- `--reasoning-format FORMAT`: controls how thought tags are parsed
  and returned. It doesn't cap thinking and doesn't save generation
  time. Treating it as a cap is the trap.
- Per request, the earlier verified file notes reasoning_effort set
  to none disables reasoning or thinking. Whether that, --reasoning
  off, and --reasoning-budget 0 behave identically for a given model
  template is UNVERIFIED. Confirm with token counts, not with what
  the client displays.

What doesn't change the problem: threads, batch sizes, mmap, and
context size change how fast tokens arrive or how many fit. None of
them bounds how many reasoning tokens the model decides to spend.
Only the reasoning switches and the overall predict cap do that,
and the predict cap also cuts off the answer and the tool call, so
it isn't a substitute for a reasoning budget.

A cap that's too tight has its own failure shape: the model gets cut
off before it plans, then issues a weak command or none at all.
That's reasoning, UNTESTED on your model. The check is empirical:
count reasoning tokens per step, count steps that end without a tool
call, and only then move the budget. Don't pick a budget number from
this file, because it doesn't contain one. Any number would be
invented.

## UNVERIFIED and UNTESTED, collected

- UNVERIFIED: the exact 9B, its quant file size, its native context,
  and whether it fits your laptop's RAM with room for KV cache.
- UNVERIFIED: generation and prompt processing speed on your laptop,
  at any thread, batch, or load mode setting.
- UNVERIFIED: what --threads -1 and --parallel -1 resolve to on your
  machine and build.
- UNVERIFIED: whether your model's template honors --reasoning off,
  --reasoning-budget, and per request reasoning_effort the same way.
- UNTESTED: every setting suggested here. Nothing was run for this
  job.
