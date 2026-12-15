# Prompt cache, cache reuse, and slots in llama-server (queue 6, job 11)

Access date: Dec 14, 2026. I didn't run the server, so I can't give you a prefill saving in seconds. What I can do is say what the official text promises, what it warns about, and how you'd measure the rest.

## Sources

- OPENED in an earlier queue and relied on here for flag spelling: official server README at build b11781, https://github.com/ggml-org/llama.cpp/blob/b11781/tools/server/README.md (accessed Dec 14, 2026, per LLAMA_SERVER_FLAGS.md). It verified `--parallel` or `-np` as the number of server slots, default -1 meaning auto.
- NOT OPENED in this job: the current official server README at HEAD. Search returned mirrors and third party writeups quoting it, and I won't dress those up as official text. Flag defaults below that come from those quotes are marked as quoted, not verified, and your pinned build's help wins if it disagrees.
- OPENED: official speculative decoding docs, https://github.com/ggml-org/llama.cpp/blob/HEAD/docs/speculative.md (accessed Dec 14, 2026). It only matters here because it confirms slots are a server wide concept, for example the ngram-mod pool is shared across all server slots.

## What the quoted official text says

- Prompt caching is on by default. The server flag is `--cache-prompt` or `--no-cache-prompt`, and there's a per request `cache_prompt` field that defaults to true. When a new request shares a prefix with what a slot already holds, the common prefix isn't reprocessed and only the differing suffix is.
- `--cache-reuse N` is the minimum chunk size for reusing cache by KV shifting. It requires prompt caching to be enabled, and its default is 0, which disables it. The per request twin is `n_cache_reuse`.
- `-cram` or `--cache-ram N` caps the host memory prompt cache in MiB, quoted default 8192, with -1 for no limit and 0 to disable.
- `--cache-idle-slots` saves idle slots into the prompt cache when a new task arrives, quoted as enabled by default and requiring cache-ram.
- `--slot-save-path` enables saving and restoring a slot's KV cache to disk through the slots endpoint. It's disabled by default, so nothing persists to disk unless you ask.
- `-np` or `--parallel` sets the slot count. Each slot is one in flight sequence with its own KV state. With auto slots, quoted writeups say the server picks four slots and a unified KV pool that all slots share. I didn't verify the auto number or the unified default from official text in this job, so both are UNVERIFIED here.
- The docs warn that logits aren't guaranteed bit for bit identical between prompt processing and token generation, or across batch sizes, so cache reuse can make results nondeterministic. That's a real cost for an experiment that compares arms. A cache hit isn't just a speed change if it can flip a token.

## Would it cut prefill for mini-swe-agent

Probably yes for the common case, and here's the reasoning, labeled as reasoning rather than a measured result. Mini-swe-agent keeps a linear history and appends each step, so each new request contains the whole conversation so far plus one new observation. That's almost the ideal shape for prefix caching: the shared prefix is everything except the newest chunk. If the same slot keeps your conversation and caching is on, prefill per step should drop from the full history to roughly the new observation plus the model's last reply. As the conversation grows, that saving grows too, because the reused part is the part that keeps getting longer.

Three things can break that happy path, and each is checkable.

1. Slot churn. If other requests take your slot between steps, your prefix may be evicted or parked in the RAM cache. Running one task at a time with `-np 1` removes the competition, but it also changes your context budget per slot, so record it as a config choice. Whether `-np 1` helps or hurts your context fit is UNVERIFIED until you check your `-c` value against it.
2. Prefix instability. Anything that changes early tokens each step, such as a timestamp, a step counter near the top, or a rewritten system prompt, breaks the common prefix at that point. Everything after the first difference gets reprocessed. Cache reuse by KV shifting is meant to rescue moved chunks, but it's off by default and I haven't verified it helps for agent histories. UNVERIFIED.
3. Template and tokenization drift. If the chat template renders the same history differently each time, the token prefix won't match even when the text looks the same. You'd see it as a low cached token count in the response timings.

## How you'd prove it instead of believing it

Run one screening task twice with identical flags, once with caching as you normally run it and once with `--no-cache-prompt`. Compare wall time per step, total prefill tokens processed, and the cached token count the server reports in its timings. If cached tokens track the growing history and prefill stays near the size of each new observation, it's working. If cached tokens stay near zero, something is breaking the prefix and `--cache-reuse` isn't your first fix. Finding the first differing token is.

Also compare the patches. If caching flips outcomes on screening tasks, you've got a determinism problem to decide on before the sealed run, not after. My call: keep caching on for speed if it proves out, but freeze the setting before screening ends and use the same setting for every arm you compare. A speed feature that only one arm gets is a confound wearing a stopwatch.

## Unverified list

- UNVERIFIED: auto slot count and unified KV default in your pinned build.
- UNVERIFIED: whether `--cache-reuse` at any value helps agent histories, and what value you'd pick.
- UNVERIFIED: seconds saved per task on a T4. The mechanism is documented, the magnitude isn't.
- UNVERIFIED: whether your client actually sends `cache_prompt` true, or leaves it to the server default. Check the request your harness sends, don't assume.
