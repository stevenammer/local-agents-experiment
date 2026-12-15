# Speculative decoding in llama.cpp (queue 6, job 10)

Access date: Dec 14, 2026. I didn't run llama-server with any of this, so every speed claim for your setup is UNVERIFIED. This file only separates what the official docs say from what they don't.

## Sources

- OPENED: official llama.cpp speculative decoding docs, https://github.com/ggml-org/llama.cpp/blob/HEAD/docs/speculative.md (accessed Dec 14, 2026, commit shown on the page as 0da2b846c5ab3a009f8ee022e065c95a3c4f4ac4). Flags and types below are from this page unless I say otherwise.
- NOT OPENED: the official Qwen3.6-35B-A3B model card. Search returned third party copies and quantizer pages that describe MTP and a 248320 padded vocabulary, but I didn't open Qwen's own card, so model side claims from those pages are UNVERIFIED here.
- NOT OPENED: any draft model repo for Qwen3.6-35B-A3B. I won't name a specific draft file as compatible when I haven't opened its page and checked its tokenizer against the target.

## What the official docs verify

- `llama-server` supports several speculative implementations, and a draft model type can be mixed with a draftless type. If you combine them, the draftless one has higher precedence.
- `--spec-type` takes a comma separated list. The values on the page are `none`, `draft-simple`, `draft-eagle3`, `draft-dflash`, `draft-dflash2`, `draft-dspark`, `draft-lilicorr`, `draft-mtp`, `ngram-cache`, `ngram-simple`, `ngram-map-k`, `ngram-map-k4v`, and `ngram-mod`. Default is `none`, so nothing is on until you turn it on.
- `--spec-default` enables the default config, which the docs say is ngram-mod.
- Draft model flags: `-md` or `--spec-draft-model` for the draft file, `-hfd` or `--spec-draft-hf` for a Hugging Face draft repo, `--spec-draft-n-max` for how many tokens to draft (default 3 on this page), `--spec-draft-n-min` (default 0), `--spec-draft-p-min`, and `--spec-draft-p-split` (default 0.10).
- Draft placement flags exist separately from target placement: `--spec-draft-ngl` for draft layers in VRAM (exact number, auto, or all, default auto), `--spec-draft-device` for draft devices, `--spec-draft-cpu-moe` and `--spec-draft-n-cpu-moe` to keep draft MoE weights on CPU, plus draft KV cache types and draft thread settings.
- `draft-mtp` uses multi token prediction heads from the main model itself. That's the one route that doesn't need a second model file, if your GGUF kept those heads. Whether your exact GGUF kept them is UNVERIFIED.
- EAGLE-3, DFlash, DSpark, and LiliCorr drafts are each trained for a specific target. The docs' supported EAGLE-3 list includes Qwen3 sizes and a Qwen3 A3B entry, but it doesn't list Qwen3.6-35B-A3B, so I can't claim an EAGLE-3 draft exists for your target from official text.
- The ngram types need no extra model. They draft from patterns already in the token history, and the docs give source code rewriting as an example use for ngram map. The ngram-mod sample command carries a note that MoEs require long drafts, with `--spec-ngram-mod-n-match 24`, `--spec-ngram-mod-n-min 48`, and `--spec-ngram-mod-n-max 64` in the example.
- The server prints acceptance statistics, including draft acceptance rate and accepted versus generated draft tokens. That's your measurement hook, and it's built in.

## Which draft families could work for Qwen3.6-35B-A3B

Honest answer: from official text I opened, only two routes are even candidates, and neither is proven for your file.

1. `draft-mtp`, if your GGUF includes the MTP heads. Third party pages say the model was trained with multi step MTP, but I didn't open Qwen's card, so that's UNVERIFIED. Test it first because it costs no extra download and no extra weights. If the heads aren't there, it won't initialize, and you'll know in one smoke run.
2. `draft-simple` with a much smaller model that shares the target's tokenizer and vocabulary. The official page says a draft is a much smaller model, and for EAGLE-3 it says the draft shares the target tokenizer. It doesn't give a compatibility table for simple drafts. A smaller Qwen family model is the obvious candidate family, but whether any specific small Qwen shares the exact 248320 padded vocabulary is UNVERIFIED from what I opened. Don't assume family name means tokenizer match. Check both GGUF metadata before you spend a batch on it.

EAGLE-3, DFlash, DSpark, and LiliCorr aren't general purpose drafts. Each needs a draft trained for your exact target, and I didn't verify that one exists for Qwen3.6-35B-A3B. Treat any such file you find as UNVERIFIED until its page says it was trained for this target and converted with the target directory, which is the conversion route the docs describe.

## Does it work with MoE offload

The docs verify that draft placement and target placement are separate knobs, including CPU MoE flags for the draft. They don't say speculative decoding is incompatible with target MoE offload, and they don't promise a speedup when the target's experts live on CPU. That second part matters. Speculation helps when verifying a batch of draft tokens is cheaper than generating them one by one. If your bottleneck is CPU expert weights and memory bandwidth, a verification batch still has to run the target, so the win could shrink or vanish. That's my reasoning, not a doc claim, and the size of the effect on a T4 with your offload settings is UNVERIFIED.

## What I'd test, one change at a time

1. Baseline first, same screening task, same flags, no speculation. Record wall time, tokens, and the server stats.
2. Then `--spec-type draft-mtp` alone, if it initializes. Compare acceptance rate and wall time, not just tokens per second.
3. Then `--spec-default` alone in a separate run, since ngram-mod needs no draft file and code rewriting is the docs' own example case.
4. Only then consider a simple draft model, after you've checked tokenizer match on paper.

Don't stack speculation on top of a prompt cache change or a sampling change in the same batch. If passes move, you won't know which lever did it, and speculation shouldn't change outputs at greedy settings anyway. If outputs do change, that's a finding to record, not a detail to wave past.
