# Model alternatives that fit 2x T4 or one T4 plus CPU offload

Access date for every source: Dec 14, 2026. I didn't run any of these models. Sizes below are file sizes from the pages I opened, not VRAM promises, because KV cache, batch buffers, and offload change what fits. The baseline is Qwen3.6-35B-A3B, and I can't claim any alternative beats it on repo level bug fixes without a head to head run in the same harness. Each entry says why it might win and what source says so. Where the source is a quantizer page rather than the upstream card, I mark the upstream claim UNVERIFIED.

## Sources

- OPENED: quantizer README for Qwen3-Coder-30B-A3B GGUF, https://huggingface.co/AtomicChat/Qwen3-Coder-30B-A3B-GGUF/blob/main/README.md (accessed Dec 14, 2026).
- OPENED: Mistral's Devstral-Small-2507 card, https://huggingface.co/mistralai/Devstral-Small-2507 (accessed Dec 14, 2026).
- OPENED: quantizer README for Qwen3.6-27B GGUF, https://huggingface.co/AlexAtomic/qwen36-27b-GGUF/blob/main/README.md (accessed Dec 14, 2026).
- NOT OPENED: upstream Qwen license for Qwen3-Coder-30B-A3B-Instruct, https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct/blob/main/LICENSE (not opened Dec 14, 2026).
- NOT OPENED: upstream Qwen license for Qwen3.6-27B, https://huggingface.co/Qwen/Qwen3.6-27B/blob/main/LICENSE (not opened Dec 14, 2026).

## Qwen3-Coder-30B-A3B-Instruct

- Size at Q4: Q4_K_M is listed at 18.6 GB in the opened quantizer README, with Q4_K_S at 17.5 GB. That fits about 30 GB of combined VRAM on paper and fits one T4 only with CPU offload, but fit at your context is UNVERIFIED.
- License: the opened page says Apache 2.0 and links the upstream license, which I didn't open, so the license is UNVERIFIED from the primary source here.
- Why it might beat the baseline: it's a coder tuned MoE with 30.5B total parameters, 128 routed experts with top 8, and a 262,144 token context as published by Qwen in the opened page. The page claims significant performance among open models on agentic coding and a specially designed function call format. A coder specialist could waste fewer steps on repo fixes than a general model. The page gives no score I can compare with the baseline, so the beat claim is a hypothesis, UNVERIFIED.
- Risk: the opened page says to always pass `--jinja` or the model can emit malformed turns. That's a harness setting to pin and record, not a reason to skip the model.

## Devstral-Small-2507, also called Devstral Small 1.1

- Size at Q4: UNVERIFIED from the page I opened. The card names a Q4_K_M GGUF file, says the model is 24 billion parameters, and says it's light enough for a single RTX 4090 or a Mac with 32GB RAM, but it doesn't give the Q4 file size in the text I read. Don't invent one. Check the file listing before you plan VRAM. On the card's own hardware claim it should fit 2x T4, and one T4 would need CPU offload, but both are UNVERIFIED for your context and harness.
- License: the opened Mistral card says Apache 2.0, for commercial and non commercial use.
- Why it might beat the baseline: the card says it's an agentic model for software engineering built with All Hands AI, that it excels at using tools to explore codebases and editing multiple files, and it reports 53.6 percent on SWE-Bench Verified with the OpenHands scaffold. That's a repo level signal from the maker. It's a different scaffold from mini-swe-agent, so it doesn't prove it'll beat Qwen3.6-35B-A3B in your harness. UNVERIFIED as a head to head claim.
- Risk: it's dense, so CPU offload on one T4 won't behave like MoE expert offload. Speed on a T4 is UNVERIFIED. The card recommends the OpenHands scaffold, which is another reason its score may not transfer.

## Qwen3.6-27B

- Size at Q4: Q4_K_M is listed at 16.5 GB in the opened quantizer README, with Q4_K_S at 15.6 GB. That fits 2x T4 on paper and may fit one T4 plus CPU offload, but fit at your context is UNVERIFIED, and dense offload is a different trade than MoE offload. Note that other quantizers list different Q4_K_M sizes for this model in search results I didn't open, so pin the exact file you download and record its size from the listing you actually use.
- License: the opened page says Apache 2.0 and links the upstream license, which I didn't open, so the license is UNVERIFIED from the primary source here.
- Why it might beat the baseline: the opened page claims agentic coding with repository level reasoning and thinking preservation, a 262,144 token native context, and it's dense 27B rather than 35B total with a small active slice, so each token uses more of the model. That could help hard fixes if speed stays usable. The page gives no SWE bench score I opened, so the beat claim is UNVERIFIED.
- Risk: it may be much slower per token on T4 hardware than the A3B baseline, and a slower model can lose on wall time even if it's smarter per step. The opened page also lists separate thinking and non thinking sampling settings, so record which mode you run.

## What I didn't do

- I didn't open any independent leaderboard ranking these three against Qwen3.6-35B-A3B in mini-swe-agent, so don't rank them from this file. The cheapest test is the same screening tasks, same harness, same context, one model change at a time, with wall time recorded next to pass or fail.
