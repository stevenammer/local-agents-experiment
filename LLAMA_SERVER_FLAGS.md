# llama.cpp server flags, verified in official text only

Access date: Dec 14, 2026. I checked these flags only in the official llama.cpp repo at github.com/ggml-org/llama.cpp. I didn't use mirrors, and I didn't run the server, so speed and fit on a T4 are UNVERIFIED here. This file verifies spelling, defaults, and the official one line meaning at one pinned build tag. Record your own build tag next to any flag you rely on, because defaults move between builds.

## Sources

- OPENED: official server README at build b11781, https://github.com/ggml-org/llama.cpp/blob/b11781/tools/server/README.md (accessed Dec 14, 2026). Every verified flag below is from this page.
- OPENED: official main README at build b11781, https://github.com/ggml-org/llama.cpp/blob/b11781/README.md (accessed Dec 14, 2026). I used it only to reach the server README. It doesn't document these flags.
- NOT OPENED: a mirror of the server README, https://git.pvlb.dev/ml-lab/llama.cpp/src/commit/dea1523043e484c6dcfaf9fc8e3495f389840f98/tools/server/README.md (not opened Dec 14, 2026). Mirrors don't count for this file, and I didn't read it.

## Verified in official text

- `--n-cpu-moe N`, also `-ncmoe`: verified. It keeps the Mixture of Experts weights of the first N layers in the CPU. The official text gives no T4 value, so any N for your card is a sweep, not a verified number. There's also `-cmoe, --cpu-moe`, which keeps all MoE weights in the CPU.
- `-fa`, also `--flash-attn [on|off|auto]`: verified. It sets Flash Attention use, and the default is auto. Whether `on` is faster or stable on a T4 is UNVERIFIED here.
- `--jinja`, also `--no-jinja`: verified. It controls whether the jinja template engine is used for chat, and the default is enabled in this README, so it isn't opt in at this build. The README also says OpenAI style function calling is supported with `--jinja`, and tool use on the Anthropic compatible route requires it.
- Reasoning and thinking off: verified, three separate switches. `-rea, --reasoning [on|off|auto]` uses reasoning or thinking in the chat, default auto, and auto detects from the template. `--reasoning-budget N` is a token budget for thinking, with -1 for unrestricted, 0 for immediate end, and a positive N for a budget, default -1. Per request, the README says `reasoning_effort` set to none disables reasoning or thinking. `--reasoning-format` only controls how thought tags are parsed and returned, so it isn't a thinking off switch by itself. Whether your model's template honors each switch the same way is UNVERIFIED here, so confirm with token counts, not just with what the client shows.
- `--cache-type-k TYPE`, also `-ctk`: verified. It sets the KV cache data type for K, default f16, with allowed values listed at this build as f32, f16, bf16, q8_0, q4_0, q4_1, iq4_nl, q5_0, and q5_1.
- `--cache-type-v TYPE`, also `-ctv`: verified. It sets the KV cache data type for V, default f16, with the same allowed values listed at this build. The official text I opened doesn't say quantized V needs flash attention, so that claim is UNVERIFIED from official text here. Check your pinned build's help before assuming any allowed value list, since lists like this change.
- `-b`, also `--batch-size N`: verified. It's the logical maximum batch size, default 2048.
- `-ub`, also `--ubatch-size N`: verified. It's the physical maximum batch size, default 512.
- `-c`, also `--ctx-size N`: verified. It's the size of the prompt context, default 0, and 0 means loaded from the model. Leaving it unset isn't a small safe context, it's the model value.
- `-ngl`, also `--gpu-layers` and `--n-gpu-layers N`: verified. It's the maximum number of layers to store in VRAM, as an exact number, auto, or all, with auto as the default at this build. Pinning `all` is a choice, not the default.
- `--parallel N`, also `-np`: verified for the server. It's the number of server slots, default -1, and -1 means auto at this build. Don't copy a default of 1 from older notes or from the command line tool without checking your build, because this official server text says auto.

## Not verified

- UNVERIFIED: which `--n-cpu-moe` value fits one T4 or two T4 cards at your context, and what speed you'll get.
- UNVERIFIED: whether `--reasoning off`, `--reasoning-budget 0`, and per request `reasoning_effort` none behave identically for Qwen3.6-35B-A3B in your build.
- UNVERIFIED: any claim that a flag is faster on a T4. The official README gives meanings and defaults, not your hardware result.
- UNVERIFIED: whether the b11781 defaults above match your pinned build. If the README and your binary disagree, your binary's help wins.
