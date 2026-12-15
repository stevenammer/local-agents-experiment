# Quant and window options: Qwen3.6-35B-A3B on 2xT4

Date-stamp: Dec 14, 2026. I didn't run this setup, so fit and speed on your cards aren't verified here. Numbers below come only from pages I opened or disk files I read, and I label the rest as reasoning, judgment, or not verified.

## Short answer (judgment)

Don't drop to a smaller weight quant just to buy window. This model's KV cache is small because most layers aren't full attention, so the window is cheap and the weights are the expensive part. My judgment: keep UD-Q4_K_M, turn on q8_0 KV for both K and V, and try 98,304 first, then 131,072. Only reach for a smaller quant if the real blocker turns out to be weight placement, split overhead, or buffers, and only reach for q4_0 KV if q8_0 still doesn't fit. That ranking is judgment, not a measurement.

## What's already established on disk

- OPENED (disk): ~/workspace/night-queue2/out/BUILD_AND_RUN_NOTES.md. It reports a reproduced model card claim of 35B total parameters, 3B activated, 40 layers, and a native context length of 262,144 tokens, with the official Qwen card marked NOT OPENED in that file. It also reports a sizing calculation for a Q4_K_M class GGUF at about 22.1 GB of tensors, with an FP16 KV cache at 20,480 bytes per token because only 10 of 40 layers use full attention. Note the 22.1 GB figure there doesn't match the 20.61 GB file size I opened today (below), so which exact file you're running isn't verified here, and that gap matters.
- OPENED (disk): ~/workspace/night-queue3/out/CONTEXT_OVERFLOW_OPTIONS.md. It already established the flag spellings `-ctk` / `--cache-type-k` and `-ctv` / `--cache-type-v` with `q8_0` and `q4_0` values, that KV quantization alone doesn't fix overflow unless you spend the savings on a larger `-c`, and that whether 98,304 or 131,072 fits on a T4 was unverified. This file adds the actual sizes and math that file didn't have.

## Model shape, from the opened card

- OPENED: https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF (accessed Dec 14, 2026; page crawl dated Dec 4, 2026). The card text I opened says 35B total and 3B activated parameters, 40 layers, a hidden layout of 10 repeats of 3 Gated DeltaNet layers plus 1 Gated Attention layer, 16 attention heads for Q and 2 for KV, a head dimension of 256, and a context length of 262,144 natively. It also advises keeping context at least 128K to preserve thinking capabilities, though that's serving advice for API setups, not a T4 fit claim.
- That layout means 10 of the 40 layers are Gated Attention and 30 are Gated DeltaNet. That's arithmetic on the opened card, not a separate source.
- The card text I opened doesn't list GGUF file sizes, so sizes below come from a file listing instead. The official Qwen repository itself is NOT OPENED here.

## Quant sizes, from the opened file listing

- OPENED: https://huggingface.co/MRKoma1/Qwen3.6-35B-A3B-GGUF/tree/main (accessed Dec 14, 2026). Every entry on that page is labeled as a duplicate from unsloth/Qwen3.6-35B-A3B-GGUF, so I'm treating it as a mirror of the Unsloth file list, not as the Unsloth repo's own listing, which I didn't open. Sizes are quoted exactly as listed, in GB as the page prints them. I haven't converted units, because the page doesn't say whether its GB is decimal or binary, and that detail isn't verified.

| File | Listed size | Saving vs UD-Q4_K_M |
| --- | --- | --- |
| Qwen3.6-35B-A3B-UD-Q4_K_M.gguf | 20.61 GB | baseline |
| Qwen3.6-35B-A3B-UD-Q4_K_S.gguf | 19.46 GB | 1.15 GB |
| Qwen3.6-35B-A3B-UD-IQ4_XS.gguf | 16.51 GB | 4.10 GB |
| Qwen3.6-35B-A3B-UD-Q3_K_XL.gguf | 15.69 GB | 4.92 GB |
| Qwen3.6-35B-A3B-UD-Q3_K_M.gguf | 15.46 GB | 5.15 GB |
| Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf | 12.30 GB | 8.31 GB |
| Qwen3.6-35B-A3B-UD-Q2_K_XL.gguf | 11.45 GB | 9.16 GB |

The savings column is my subtraction on the listed sizes. Everything else about these files, including how they score, isn't verified from opened pages.

## KV cache math, with assumptions labeled

Formula, from an opened guide: KV cache bytes = 2 (for K and V) x layers x KV heads x head dimension x bytes per value x tokens.

- OPENED: https://axiomi.si/guides/kv-cache-quantization (accessed Dec 14, 2026). It gives that formula, says llama.cpp's `q8_0` and `q4_0` cache types store values in blocks of 32 with one 16-bit scale per block, working out to 8.5 and 4.5 bits per value against 16 for f16, and notes that models with linear attention layers already have much smaller caches, so quantizing them saves fewer gigabytes. Its own load-log check on a small model showed q8_0 at 53 percent of the f16 cache and q4_0 at 28 percent, matching the bits-per-value ratio. That's their measurement on their model, not yours.

Assumptions for this model, each labeled:

1. Only the 10 Gated Attention layers grow a per-token KV cache, and the 30 Gated DeltaNet layers don't add per-token KV. The 10-of-40 split comes from the opened card layout above and matches the disk sizing note. Whether llama.cpp allocates any per-token state for the DeltaNet layers in your build isn't verified here, so treat the totals as a floor, not a promise.
2. KV heads = 2 and head dimension = 256, both from the opened card.
3. Bytes per value: 2 for f16, 8.5/8 = 1.0625 for q8_0, 4.5/8 = 0.5625 for q4_0, from the opened guide's bits-per-value figures.
4. One request slot. If your server runs more slots, multiply. Your slot count isn't verified here.

Math: 2 x 10 layers x 2 KV heads x 256 head dim x 2 bytes = 20,480 bytes per token at f16, which is 20 KiB per token. That matches the 20,480 figure already on disk, which is a good sign the assumptions line up with the earlier sizing work.

| Window | f16 KV | q8_0 KV | q4_0 KV |
| --- | --- | --- | --- |
| 65,536 | 1.25 GiB | 0.66 GiB | 0.35 GiB |
| 98,304 | 1.88 GiB | 1.00 GiB | 0.53 GiB |
| 131,072 | 2.50 GiB | 1.33 GiB | 0.70 GiB |
| 262,144 | 5.00 GiB | 2.66 GiB | 1.41 GiB |

These are my calculations from the labeled assumptions, rounded to two decimals. Two useful readings:

- At your current 65,536 window, switching f16 to q8_0 frees about 0.59 GiB, and q4_0 frees about 0.90 GiB. That's real but small next to a 20.61 GB weight file.
- Holding the KV budget fixed at what f16 costs at 65,536 (1.25 GiB), q8_0 would fit roughly 123,000 tokens and q4_0 roughly 233,000 tokens, on cache math alone. Whether the rest of the system lets you use that isn't verified.

## The 2xT4 budget, honestly bounded

Your setup as given to me: 2xT4, about 30 GB total. I haven't verified usable VRAM per card, how llama.cpp splits this model across the two cards in your build, compute buffers, fragmentation, or whether a vision projector file is loaded. All of that is not verified, and it's where a paper fit usually dies.

With that caveat, the nominal arithmetic is friendly. UD-Q4_K_M at 20.61 GB listed leaves roughly 9.4 GB of the roughly 30 GB total before KV, buffers, and split inefficiency. Even f16 KV at 131,072 is 2.50 GiB by the math above, and q8_0 at 131,072 is 1.33 GiB. So on paper the window isn't what's squeezing you. If 65,536 is currently a hard ceiling in practice, my reasoning is that something other than raw KV bytes is setting it, such as per-card split balance, buffers, an offload setting left over from a single-card config, or a file that's bigger than 20.61 GB (remember the disk note's 22.1 GB figure). I can't tell which from here. That's reasoning, not a diagnosis.

## Tradeoffs

Keeping UD-Q4_K_M and quantizing KV to q8_0:

- Buys: about 0.59 GiB at 65,536, or a 131,072 window for about the same KV bytes as f16 at 98,304. No redownload, one restart.
- Costs: the opened guide says a quantized value cache needs Flash Attention, that the default `--flash-attn auto` turns it on, and that on NVIDIA GPUs you should keep K and V types the same because standard CUDA builds only compile Flash Attention kernels for matched pairs. It also describes q8_0 quality loss as very small on most models, citing Ollama's wording. That's their summary, not a measurement on this model or your tasks, so quality here is not verified. Speed on a T4 is also not verified; the guide's own speed test was CPU-only and it says so.

Dropping to q4_0 KV:

- Buys: about 0.63 GiB more than q8_0 at 131,072 (0.70 GiB against 1.33 GiB). That's the whole prize, and it's small.
- Costs: the opened guide calls q4_0 the setting most likely to hurt long conversations and says errors are more noticeable at higher context sizes. Reasoning, not measured: since the extra saving is under a gigabyte at the window you're targeting, the quality risk buys very little here. I'd only try it if q8_0 at your target window doesn't load.

Dropping to a smaller weight quant:

- Buys: real gigabytes. UD-Q3_K_XL frees 4.92 GB against UD-Q4_K_M on listed sizes, and UD-IQ3_XXS frees 8.31 GB. That's several times what any KV change frees, so if weight placement is the blocker, this is the lever that moves it. Reasoning: a smaller file could also let more of the model sit on GPU instead of CPU, which usually helps speed, but I haven't measured that and won't put a number on it.
- Costs: reasoning, not measured. Fewer bits per weight means a coarser approximation of every weight, all the time, on every token, whereas KV quantization only coarsens the cache. For coding work where you're already fighting a small model's reliability, I'd expect the weight drop to be the riskier quality trade, and I have no opened benchmark for these exact files to say how big the drop is. That effect size is not verified. There's also a download and a config change, and you'd be changing two things at once if you pair it with a window raise, which muddies the comparison.

## Recommendation (judgment)

1. First, check what file you're actually running and its size on disk, since the disk note says 22.1 GB and the listing I opened says 20.61 GB for UD-Q4_K_M. That one fact changes the headroom math.
2. Keep UD-Q4_K_M. Set `-ctk q8_0 -ctv q8_0` with Flash Attention on, raise `-c` to 98,304, and rerun an overflowed task. Record peak VRAM per card, not just total, plus step time.
3. If that loads and behaves, try 131,072 the same way. The card advises at least 128K for thinking capability, and 131,072 is inside the card's stated native 262,144, so you aren't asking the model to extrapolate.
4. If it won't load, read the load log before changing quants. If the failure is split balance or buffers, a smaller quant is the fix and UD-Q3_K_XL is my pick as the first step down, since it frees about 4.92 GB while staying in the Q3 family rather than jumping to IQ3 or Q2. That pick is judgment. If the failure is genuinely KV bytes, which the math says is unlikely, then q4_0 KV is the cheaper experiment.
5. Whatever you change, change one thing at a time and keep the overflowed task as the test, so you know what bought the room.

## Sources and status

- OPENED: https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF (accessed Dec 14, 2026). Card shape, layout, KV heads, head dim, native context. No file sizes in the text I opened.
- OPENED: https://huggingface.co/MRKoma1/Qwen3.6-35B-A3B-GGUF/tree/main (accessed Dec 14, 2026). File sizes, each entry labeled as a duplicate from the Unsloth repo. The Unsloth repo's own file listing is NOT OPENED.
- OPENED: https://axiomi.si/guides/kv-cache-quantization (accessed Dec 14, 2026). KV formula, bits per value, Flash Attention requirement, matched K/V pairs on NVIDIA, quality summaries. A guide, not llama.cpp's own docs; the official llama.cpp documentation is NOT OPENED here.
- OPENED (disk): ~/workspace/night-queue2/out/BUILD_AND_RUN_NOTES.md and ~/workspace/night-queue3/out/CONTEXT_OVERFLOW_OPTIONS.md (read Dec 14, 2026).
- NOT OPENED: the official Qwen/Qwen3.6-35B-A3B repository, any benchmark of these exact GGUF files, and any T4-specific fit or speed report. Search-result snippets I saw along the way aren't cited for any number in this file.
- Not verified: usable VRAM and split behavior on your 2xT4 host, compute buffers, slot count, DeltaNet state allocation in your build, quality or speed effects of any option above, and which exact GGUF file you're currently running.
