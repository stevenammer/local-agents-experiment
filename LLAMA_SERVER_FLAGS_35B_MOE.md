# llama-server flags for a 35B MoE on 2x T4 at 65536 ctx (MUSE QUEUE 10, job 7)

Verdict: fit first, speed second. The flags that decide whether a
35B MoE runs at all in this setup are `--parallel`, `-ngl`, and
`--n-cpu-moe`. The KV cache type decides how much room the 65536
window leaves for weights. Flash attention and ubatch size are
tuning knobs you touch after it loads. Doc 33 doesn't specify the
model or the quant, so there's no honest VRAM total to compute here.
Any number that needs the quant, the layer count, or the KV head
dimensions is marked UNVERIFIED, and the ranking below is judgment
built on sourced flag semantics, not a benchmark.

## Source status

- OPENED Dec 14, 2026:
  https://raw.githubusercontent.com/ggml-org/llama.cpp/b11406/tools/server/README.md
  All flag spellings and defaults below are pinned to build tag
  b11406. A different build may differ, and the batch's build is
  UNVERIFIED here.
- OPENED Dec 14, 2026:
  https://www.nvidia.com/en-au/data-center/tesla-t4/
  NVIDIA's own spec page lists the T4 at 16 GB GDDR6, so 2x T4 is
  2x 16 GB. That's per card memory, not one pooled 32 GB, and how
  llama.cpp splits across cards is governed by `--split-mode`, whose
  default at b11406 is layer split.
- NOT OPENED: the model card, the quant file, and any benchmark of
  this setup. Speed claims for individual flags are UNVERIFIED unless
  the README states them, and it mostly doesn't.

## Ranked flags

### 1. `--parallel 1` (also `-np 1`)

The README defines it as the number of server slots, default -1,
where -1 is auto. One agent run is one conversation, so extra slots
buy nothing and they share the KV pool. The README's
`--kv-unified-per-slot` entry confirms slots and context interact:
when it's set without `-c`, the shared KV pool is sized to
n_parallel times N. The exact per slot context arithmetic at
`-c 65536` with auto slots is UNVERIFIED from the opened text, which
is itself a reason to pin `--parallel 1`. Then 65536 means one slot
gets the window you asked for. Trade: no concurrent requests. For a
single agent that's not a real loss.

### 2. `-ngl all` (also `--gpu-layers`, `--n-gpu-layers`)

Defined as the max number of layers to store in VRAM, taking an exact
number, `auto`, or `all`, default `auto`. There's also `--fit`,
default on, which adjusts unset arguments to fit device memory. With
a MoE this big, `auto` plus fit may already do something reasonable,
but "reasonable" is UNVERIFIED, and silent adjustment makes runs hard
to compare. Setting `-ngl all` and moving experts to CPU with the
next flag makes the placement explicit and repeatable. Trade: if it
doesn't fit, it fails loudly instead of quietly shrinking something.
For an experiment that's a feature, but only if someone is watching
the log.

### 3. `--n-cpu-moe N` (also `-ncmoe N`), with `--cpu-moe` as the fallback

Defined as keeping the MoE weights of the first N layers in the CPU.
`--cpu-moe` keeps all of them there. This is the main fit lever for
a MoE, because expert weights are the bulk of the model and only
some experts fire per token. That last clause is general MoE
knowledge, not from the opened README, so treat the size of the win
as UNVERIFIED. The honest procedure is a sweep: start from
`--cpu-moe`, confirm it loads at 65536 ctx, then lower N until it
stops fitting or stops getting faster, and keep the smallest N that
loads with headroom. I won't name an N, because the right value
depends on the quant and layer count, which doc 33 doesn't give.
Trade: expert weights in CPU RAM means CPU compute and PCIe traffic
on the expert path, so generation speed drops as N rises. How much
is UNVERIFIED here. It also needs enough system RAM, which is
UNVERIFIED for the batch machine.

### 4. `--cache-type-k q8_0 --cache-type-v q8_0` (also `-ctk`, `-ctv`)

Defined as the KV cache data type for K and V, default f16, with
q8_0 and q4_0 among the allowed values. At 65536 ctx the KV cache is
a first order memory cost, so this flag decides how much VRAM is
left for weights. Bit width arithmetic says q8_0 stores roughly half
the bytes of f16 per element, ignoring scales and overhead, and
q4_0 roughly a quarter. That's arithmetic, labeled an estimate, and
the real saving is UNVERIFIED without the model's KV dimensions.
Start at q8_0. It's the conservative step down. Only try q4_0 if q8_0
still doesn't fit, and treat any quality or tool calling change at
q4_0 as UNVERIFIED until measured, because the opened README says
nothing about quality either way. Trade: memory for precision, with
the size of both sides unmeasured here.

### 5. `-fa on` (also `--flash-attn`)

Defined as setting Flash Attention use to on, off, or auto, default
auto at b11406. Since auto is already the default, `-fa on` mostly
protects against a build where the default differs, and makes the
config say what it means. Whether auto actually enables it for this
model and these cards is UNVERIFIED here. Trade: if the build or
model doesn't support it, forcing on could fail where auto would
have fallen back. That fallback behavior is also UNVERIFIED from the
opened text, so check the server log after changing it.

### 6. `-ub 512` to start (also `--ubatch-size`)

Defined as the physical maximum batch size, default 512, with
`-b`/`--batch-size` as the logical maximum at default 2048. Ubatch
sizes the compute buffers, so raising it can speed prompt processing
and cost VRAM, and lowering it can rescue an out of memory load at
some speed cost. Both directions of that trade are inference from
the flag's definition, not measured, so they're UNVERIFIED. Keep
512 until the model loads and runs. Then, if prompt processing is
the bottleneck and there's VRAM headroom, try raising it as its own
one change experiment. Don't tune it while fit is still in question,
because it confounds the `--n-cpu-moe` sweep.

## A starting point, with the unknowns left visible

```text
llama-server -m <model.gguf> -c 65536 --parallel 1 -ngl all \
  --n-cpu-moe <N from the sweep> \
  --cache-type-k q8_0 --cache-type-v q8_0 -fa on -ub 512 --jinja
```

`--jinja` is in there because tool calling needs it, per job 6, and
at b11406 it defaults to enabled anyway. Everything in angle
brackets is a real unknown, not a placeholder I forgot to fill. The
quant decides whether this fits at all: a 35B model at a small quant
and the same model at a large quant are different problems, and doc
33 doesn't say which one this is.

## What would change the ranking

- If the quant is small enough that everything fits in VRAM with the
  65536 KV cache, `--n-cpu-moe` drops off the list and `-ub` becomes
  the interesting knob.
- If system RAM is tight, `--cpu-moe` may not be available as a
  fallback, and KV cache type plus quant choice carry the whole fit.
- If two agents ever run against one server, `--parallel` stops
  being free, and per slot context has to be verified before anyone
  trusts the 65536 number.

All three are conditional because the inputs aren't specified. The
ranking holds for the stated shape: one agent, one 35B MoE, 2x T4,
65536 ctx, fit not yet proven.
