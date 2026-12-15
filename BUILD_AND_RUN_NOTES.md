# Qwen3.6-35B-A3B in GGUF on llama.cpp: build and run notes

Date accessed for every opened page below: Dec 14, 2026. Each item is claim, source, date, and trust. I didn't run the model, so nothing here is my own measurement.

## Does the model exist?

Claim: yes, as far as the pages I opened show. A Hugging Face repository for a quantized variant says it's a quantization of Qwen/Qwen3.6-35B-A3B, and it reproduces a model card describing 35B total parameters, 3B activated, 40 layers, 256 experts with 8 routed plus 1 shared activated, and a native context length of 262,144 tokens.
Source: https://huggingface.co/pahajokiconsulting/Qwen3.6-35B-A3B-MXFP4 (accessed Dec 14, 2026; page crawl dated Nov 7, 2026). Trust: medium. It's a third-party repository reproducing the card, and I didn't open the official Qwen repository itself, so the official card is NOT OPENED here. Treat the numbers as card claims, not as independently checked facts.

## Recommended sampling settings

All four presets below come from the reproduced model card on that same page, accessed Dec 14, 2026. Trust: medium, for the reason above. The card also warns that support for sampling parameters varies by inference framework, so check that your llama.cpp build actually honours presence penalty and min_p before you rely on them.

- Thinking mode, general tasks: temperature 1.0, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 1.5, repetition_penalty 1.0.
- Thinking mode, precise coding tasks: temperature 0.6, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 0.0, repetition_penalty 1.0. This is the preset I'd start from for coding work, since it's the one the card labels for precise coding.
- Instruct or non-thinking mode, general tasks: temperature 0.7, top_p 0.8, top_k 20, min_p 0.0, presence_penalty 1.5, repetition_penalty 1.0.
- Instruct or non-thinking mode, reasoning tasks: temperature 1.0, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 1.5, repetition_penalty 1.0.

Claim: the model thinks by default and emits its thinking before the final answer, it doesn't officially support the older soft switches for toggling thinking, and you turn thinking off through API or chat template parameters instead. The card also describes an option to preserve thinking traces from earlier messages, which it says can help agent scenarios and KV cache reuse.
Source: https://huggingface.co/pahajokiconsulting/Qwen3.6-35B-A3B-MXFP4 (accessed Dec 14, 2026). Trust: medium. The exact llama.cpp flag spelling for these options is UNVERIFIED from anything I opened, so don't copy an API example into a llama.cpp command line and assume it'll work.

Claim: the card's own benchmark notes used temperature 1.0 and top_p 0.95 for its coding agent evaluations, with a 200K context window in one case and top_k 20 with a 256K context in another.
Source: https://huggingface.co/pahajokiconsulting/Qwen3.6-35B-A3B-MXFP4 (accessed Dec 14, 2026). Trust: medium as a statement of what the card says. It isn't evidence that those settings are best for your workload, and the contexts are far beyond a 16 GB card.

## Known issues on 16 GB cards, crashes, and slowdowns

Claim: a llama.cpp issue opened Dec 9, 2026 reports intermittent CUDA illegal memory access errors on Windows with a vision projector loaded, across several models including Qwen3.5 family models, on a 10 GB card. In a long prompt probe at context 32768, one Qwen3.5 based model crashed at 32,754 prompt tokens, just below the limit, while other models behaved differently, and turning flash attention off didn't reliably prevent crashes. The reporter also links an earlier report involving Qwen3.5-35B-A3B with a vision projector, which I didn't open.
Source: https://github.com/ggml-org/llama.cpp/issues/34157 (accessed Dec 14, 2026; published Dec 9, 2026). Trust: medium-high that the reporter saw this, since it's a detailed first-hand report with logs and counts. Trust: low that it predicts your setup, because it's Windows, it's tied to a vision projector, the card is 10 GB rather than 16 GB, and the models aren't exactly Qwen3.6-35B-A3B in text-only GGUF use. The linked earlier report is NOT OPENED.

Claim: I didn't find, in the pages I opened, a verified report of Qwen3.6-35B-A3B crashing specifically at context 32768 on a 16 GB NVIDIA card under Linux. That doesn't mean it doesn't happen. It means it's UNVERIFIED here, and you shouldn't cite this file for it either way.

Claim: leaving too little VRAM headroom can cause out-of-memory failures at the first long prompt, and the suggested fixes are to move one more expert layer to the CPU or lower the micro-batch size.
Source: https://dev.to/donald_lee_707b59c456e304/how-to-pick-n-cpu-moe-in-llamacpp-qwen36-35b-a3b-on-12-16-and-24-gb-gpus-43f3 (accessed Dec 14, 2026; published Sep 29, 2026). Trust: medium. It's practical advice tied to a worked sizing calculation, not a crash report.

## How much to offload with --n-cpu-moe on 16 GB

Claim: for a Q4_K_M class GGUF of this model at about 22.1 GB of tensors, a sizing calculation from the file header puts expert tensors at about 0.45 GiB per layer, everything else at about 2.56 GB, and the FP16 KV cache at 20,480 bytes per token because only 10 of 40 layers use full attention. That works out to roughly 0.625 GiB of KV cache at 32K context. On a 16 GB card it recommends `--n-cpu-moe 13` at 32K context, using about 15.8 GiB of VRAM and 6.4 GiB of system RAM, and `--n-cpu-moe 17` at 128K context.
Source: https://dev.to/donald_lee_707b59c456e304/how-to-pick-n-cpu-moe-in-llamacpp-qwen36-35b-a3b-on-12-16-and-24-gb-gpus-43f3 (accessed Dec 14, 2026; published Sep 29, 2026). Trust: medium for the arithmetic, since it shows its inputs. The author sells a planner tool for exactly this calculation, which is disclosed on the page, so treat the recommendation as informed but not neutral.

Claim: a user report on a 16 GB RTX 5070 Ti with 32 GB of DDR5 RAM, running a Q4_K_M class GGUF, found `--n-cpu-moe 20` to be the sweet spot, using 12.7 GB of VRAM, and later found that an automatic fit option chose 19 and then 18 layers as headroom settings changed.
Source: https://ai-digest.pages.dev/post/d99878db-20b4-4a4b-b94b-0cc360d1422c (accessed Dec 14, 2026; the page gives no clear publication date, only a relative age). Trust: low to medium. It's a digest of a social post, the hardware is much newer and faster than a T4, and the layer count disagrees with the calculation above. The disagreement is the useful part: don't copy a single number, sweep it on your own card.

Claim: I found no T4-specific `--n-cpu-moe` number in the pages I opened. A T4 value is UNVERIFIED here. Given the two sources above bracket 13 to 20 for 16 GB cards at different contexts and headroom choices, starting high and stepping down while watching VRAM is the method both sources support.

## Tokens per second with partial CPU offload, 12 to 30 GB of RAM

Claim: the sizing article estimates 31 to 53 tok/s decode on a 16 GB card at 32K context with `--n-cpu-moe 13`, and 21 to 35 tok/s at 128K context with `--n-cpu-moe 17`, assuming dual-channel DDR5-5600 system RAM. It states plainly that these are ranges from memory bandwidth, not benchmarks.
Source: https://dev.to/donald_lee_707b59c456e304/how-to-pick-n-cpu-moe-in-llamacpp-qwen36-35b-a3b-on-12-16-and-24-gb-gpus-43f3 (accessed Dec 14, 2026; published Sep 29, 2026). Trust: low to medium. It's a model, not a measurement, and a T4 with slower system RAM won't match its assumptions.

Claim: the 16 GB RTX 5070 Ti report above measured 51.2 tok/s generation with all experts on the CPU, 78.7 tok/s with `--n-cpu-moe 20`, and 79.3 tok/s at 128K context, on 32 GB of DDR5 RAM. Later edits report higher figures under different settings, up to about 98 tok/s generation in a bench tool.
Source: https://ai-digest.pages.dev/post/d99878db-20b4-4a4b-b94b-0cc360d1422c (accessed Dec 14, 2026; no clear publication date on the page). Trust: low to medium. It's one user's evolving report, the numbers change as settings change, and none of it transfers directly to a T4.

Claim: system RAM needed for the offloaded experts at 16 GB VRAM is about 6.4 GiB at 32K context and 8.2 GiB at 128K context in the sizing calculation, which fits inside a 12 to 30 GB RAM budget on paper. Total process RAM, including the embedding table, buffers, and the operating system, isn't given, so the full footprint is UNVERIFIED.
Source: https://dev.to/donald_lee_707b59c456e304/how-to-pick-n-cpu-moe-in-llamacpp-qwen36-35b-a3b-on-12-16-and-24-gb-gpus-43f3 (accessed Dec 14, 2026; published Sep 29, 2026). Trust: medium for the expert bytes, low for total RAM planning.

## Flags

- NOT OPENED: the official Qwen model card repository, and the earlier llama.cpp issue linked from the Dec 9, 2026 report.
- UNVERIFIED: any T4-specific offload number or speed, a Qwen3.6-35B-A3B crash at context 32768 on a 16 GB Linux card, exact llama.cpp flag spellings for thinking controls, and total system RAM footprint.
- The two 16 GB sources disagree on the offload count, 13 versus 20, because they assume different context, headroom, and hardware. Sweep on your own card and record VRAM, context, quant, and RAM speed with every speed number, or the numbers won't mean anything later.
