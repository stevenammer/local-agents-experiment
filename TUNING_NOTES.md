# Job 7: TUNING_NOTES.md

Read date for every source below: 2026-12-14. I cite only pages I actually opened that day. Target setup: a 35B mixture of experts Q4 model on one 15 GB T4 with the rest on CPU, driven by mini-swe-agent, with Qwen3.5 or Qwen3.6 thinking controlled in llama.cpp server. I didn't test any of this on a T4, so T4 specific numbers are UNVERIFIED and every value below is a starting point to sweep, not a promise. Try the changes in the order given, one at a time, and keep a note of tokens per second, peak VRAM, and whether the run finished.

## A. llama.cpp flags for the 35B MoE on a 15 GB T4

### A1. Set the context first, before you tune offload

- Change: start with `-c 32768` and one server slot, then raise context only after the model loads and runs a long prompt cleanly. Don't start at the model's full trained context.
- Source: the KV cache grows with context and lives on the GPU, so context you request is VRAM you can't give to experts, and you should set context to what you actually need before sweeping offload (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). A Qwen3.5 guide likewise suggests loading at a modest context such as 8K or 16K with one request slot, reading the memory report, then increasing one change at a time (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).
- Risk: 32K may be too small for long agent histories, so tasks can fail on context even when the server is healthy. That's a task failure, not an out of memory failure, and you shouldn't confuse the two.

### A2. Keep `-ngl all` and control memory with `--n-cpu-moe`

- Change: use `-ngl all --n-cpu-moe N`, starting with a high N that surely fits, for example N at 32, then step N down and measure at each stop. For a 15 GB card, treat the neighborhood in the twenties as the sweep zone and don't copy a single number. That starting zone is my interpolation and it's UNVERIFIED on a T4.
- Source: `--n-cpu-moe N` keeps the MoE feed forward weights of the first N layers in system RAM, higher N uses less VRAM and more CPU, and the recommended method is to start high, step down, find the speed cliff, then back off one step (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). The same page gives a 12 GB card config at `--n-cpu-moe 25` with 64K context and a 16 GB config at `--n-cpu-moe 20` with 32K context, both community reported (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14).
- Risk: lowering `-ngl` instead sends whole layers, including attention, to CPU, which is the expensive part (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). Also, pinning `-ngl` and `--n-cpu-moe` switches off llama.cpp automatic fit for weight placement, so a bad N won't be rescued for you (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).

### A3. Turn flash attention on explicitly

- Change: add `-fa on` (the same flag is spelled `--flash-attn on`).
- Source: flash attention is described as a fused attention kernel with lower VRAM use and faster attention at long context, close to free on supported hardware (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). An out of memory guide also says a quantized V cache needs flash attention, and with `-fa off` the server refuses to start in that combination (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).
- Risk: whether your exact llama.cpp build enables flash attention well on a T4 is UNVERIFIED here. If `-fa on` errors or slows things down, fall back to `-fa auto` as a single change and record it, because then quantized V cache may not be available.

### A4. Only if it still doesn't fit, quantize the KV cache

- Change: add `--cache-type-k q8_0 --cache-type-v q8_0`. Don't do this for speed.
- Source: quantized KV is a memory feature, not a speed feature, and f16 KV is reported faster than q8_0 when it fits (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). An 8 bit cache uses about half the memory of the default 16 bit cache (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).
- Risk: you pay conversion compute and some precision for the memory saving, and the quality effect on your tasks is UNVERIFIED, so test it on your own prompts before you rely on it (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).

### A5. Shrink batch buffers to buy back expert layers

- Change: try `-b 1024 -ub 256`. If compute buffer allocation still fails, lower `-ub` first, then `-b`.
- Source: batch buffers are allocated on the GPU, shrinking them frees VRAM you can hand back to experts through a lower `--n-cpu-moe`, and the cost is slower prompt processing while generation is barely affected (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14). Defaults are `-b` 2048 and `-ub` 512, and compute buffers are reserved from those batch sizes (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).
- Risk: prompt processing gets slower, which matters in an agent loop that resends a growing history every step, so measure end to end task time and not just generation tokens per second.

### A6. Read out of memory failures by where they happen

- Change: when it fails, change the one knob that matches the failure point. Loading failure with `cudaMalloc failed: out of memory` then `unable to allocate CUDA0 buffer` means GPU weights are too big, so raise `--n-cpu-moe` or lower `-ngl`. Context creation failure with `failed to allocate compute pp buffers` means KV cache or compute buffers, so lower `-c`, quantize the cache, or lower `-ub`. A mid request `CUDA error: out of memory` means a buffer grew after startup, so leave more headroom and lower `-ub`.
- Source: that three way split, with those exact log lines and first fixes, is tabulated in the out of memory guide I opened (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14). It also warns that a sudden two to three times slowdown with no error is usually a silent VRAM spill into system memory, fixed by stepping `--n-cpu-moe` back up one (https://openclawdc.com/blog/llama-cpp-moe-offload-flags-explained/, read 2026-12-14).
- Risk: current builds size themselves to the GPU only for settings you didn't set, so pinned `-ngl`, pinned `-c`, and MoE offload flags each switch off part of that safety net (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14). If you're stuck, strip the pinned flags once as a diagnostic and let fit choose, then pin the values it picks.

### A7. Prove it at peak, not on a short prompt

- Change: before you call a config good, send your longest real agent prompt at your real concurrency for a few minutes while watching VRAM.
- Source: a server that only works on short prompts will fail on the first long document, and mid run out of memory reports show the whole process stopping rather than one request failing (https://www.sector88.co/blog/llama-cpp-cuda-out-of-memory-fix, read 2026-12-14).
- Risk: this costs time up front, but skipping it risks a crash hours into a batch, which is worse.

## B. mini-swe-agent configuration

### B1. Set a real step limit, because the default config example doesn't

- Change: set `agent.step_limit` to a positive number that matches your task budget, for example 50 for a first run, and record it. Don't leave it at 0.
- Source: the default config example shows `step_limit: 0` with `cost_limit: 3.` (https://mini-swe-agent.com/v1/advanced/yaml_configuration/, read 2026-12-14). The control flow code raises the limits exception only when `0 < step_limit <= n_calls` or the cost condition holds, so 0 means the step limit never fires (https://mini-swe-agent.com/v1/advanced/control_flow/, read 2026-12-14).
- Risk: too low a limit cuts off tasks that were about to finish, so treat the first value as a measurement setting and adjust from finished versus cut off counts.

### B2. Don't rely on cost_limit for a local model

- Change: keep `agent.cost_limit` set if you want, but budget the local run with step limit and wall time instead.
- Source: the local models guide says you either ignore cost tracking errors or update the model registry to include your local model, and its config example still shows `cost_limit: 3.` (https://mini-swe-agent.com/latest/models/local_models/, read 2026-12-14). The model class code I opened sets cost to 0.0 when cost calculation fails and cost tracking is set to ignore errors (https://mini-swe-agent.com/latest/models/local_models/, read 2026-12-14).
- Risk: if local cost stays at zero, `cost_limit` can't stop a runaway task, so a missing step or time limit means the only stop is you.

### B3. Set the command timeout and a wall clock limit separately

- Change: set `environment.timeout` for each bash command, for example 60 seconds to start, and set `agent.wall_time_limit_seconds` for the whole task if your installed version supports it. Verify the wall clock key in your version's config before you trust it, because I saw it in a benchmark config example, not in the default agent code I opened.
- Source: the YAML example sets `environment.timeout: 60` with a docker environment class (https://mini-swe-agent.com/v1/advanced/yaml_configuration/, read 2026-12-14). The control flow code treats a command timeout as a non terminating error, tells the model the command timed out and was killed, and continues the loop (https://mini-swe-agent.com/v1/advanced/control_flow/, read 2026-12-14).
- Risk: a short command timeout kills legitimate long tests and the agent may retry them and burn steps, while no wall clock limit lets a slow local model run for hours on one task.

### B4. Cap output length through model_kwargs, and handle the cut off case in the format error template

- Change: pass a bounded `max_tokens` in `model.model_kwargs`, and keep a `format_error_template` that tells the model it hit the output limit and must finish with exactly one bash tool call.
- Source: `model_kwargs` is passed directly to `litellm.completion`, so it's the channel for local endpoint settings such as `api_base` and `custom_llm_provider` (https://mini-swe-agent.com/latest/models/local_models/, read 2026-12-14). The local models config example includes a format error branch for `finish_reason` length that says the response was cut off before a tool call and asks for a concise reply with exactly one bash tool call (https://mini-swe-agent.com/latest/models/local_models/, read 2026-12-14).
- Risk: too small a cap truncates thinking before any action appears, and the agent then spends steps on format errors instead of work. Pair this with section C rather than raising the cap blindly.

### B5. If the model returns the wrong format, fix the format contract, not just the prompt

- Change: pick one action format and make the system template, instance template, format error template, and parser all agree. If you switch to a custom `action_regex`, change every template to match.
- Source: by default mini-swe-agent parses actions from markdown bash code blocks, you can customize parsing with `action_regex`, and if you set a custom regex you must use the same output format across all prompt templates (https://mini-swe-agent.com/v1/advanced/yaml_configuration/, read 2026-12-14). The control flow code raises a format error when the reply contains zero or multiple actions, appends that error as a user message, and continues (https://mini-swe-agent.com/v1/advanced/control_flow/, read 2026-12-14).
- Risk: a mismatch doesn't crash the run, it quietly wastes steps, so count format errors per task as a first class metric.

### B6. For a model that thinks too long, control thinking at the server first

- Change: don't try to fix long thinking only inside mini-swe-agent templates. Set the thinking switch in llama.cpp server as in section C, then use step limit, wall time, and `max_tokens` as backstops.
- Source: mini-swe-agent passes model settings through `model_kwargs` to litellm, while the thinking switch itself lives in the chat template and server flags covered in section C (https://mini-swe-agent.com/latest/models/local_models/, read 2026-12-14).
- Risk: template pleas to think briefly are UNVERIFIED as a control, and they can also degrade the reasoning you wanted, so measure thinking tokens and task success together.

## C. Qwen3.5 and Qwen3.6 thinking mode in llama.cpp server

### C1. Turn thinking off at server startup for the baseline run

- Change: for Qwen3.6, start llama-server with `--jinja --reasoning off`. For Qwen3.5, start with `--jinja --chat-template-kwargs '{"enable_thinking":false}'`. Run one short request and confirm there's no long thought block before you start the agent.
- Source: a Qwen3.6 llama.cpp page says the official card thinks by default, doesn't officially support `/think` or `/nothink`, and gives `--reasoning off` or `enable_thinking: false` as the toggle, with `--reasoning` defaulting to auto (https://amdai.net/thinking/, read 2026-12-14). A Qwen3.5 guide says the llama.cpp startup option is `--chat-template-kwargs '{"enable_thinking":false}'` with a compatible Jinja template, and that Qwen3.5 doesn't officially support the Qwen3 prompt text soft switches (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).
- Risk: defaults differ by size and checkpoint, and that guide warns not to assume every Qwen3.5 size uses the same default, so set the switch explicitly when reproducibility matters (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14). Also, hiding reasoning in the UI doesn't stop the model generating it, so verify by token counts and latency, not by what the client displays (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).

### C2. If you want some thinking, cap it with a reasoning budget

- Change: try `--reasoning on --reasoning-budget N` with a modest N you choose and record, instead of leaving thinking unrestricted. Use `--reasoning-budget 0` only as a diagnostic that thinking can be ended immediately.
- Source: the Qwen3.6 page cites the llama-server README values as `-1` unrestricted by default, `0` ends thinking immediately, and a positive N is a token budget (https://amdai.net/thinking/, read 2026-12-14).
- Risk: whether your exact build and template honor the budget the same way is UNVERIFIED here, and a budget that's too small can cut reasoning mid plan and produce worse actions, so compare task success at the same step limit.

### C3. Use per request switches only after the server baseline works

- Change: once the server baseline is proven, test per request `chat_template_kwargs` with `enable_thinking` false, or `reasoning_effort` none, as a single change.
- Source: the Qwen3.6 page gives a request body with `reasoning_effort` none and `chat_template_kwargs` enable_thinking false, and says per request reasoning effort none disables thinking when the template honors it (https://amdai.net/thinking/, read 2026-12-14). The Qwen3.5 guide says request level parameters may override server defaults (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).
- Risk: "may override" and "when the template honors it" mean a per request switch can silently do nothing, so don't mix server and request switches until you've verified each one alone.

### C4. Don't use temperature as a thinking switch

- Change: keep sampling settings fixed while you test thinking on versus off, then tune sampling as its own change.
- Source: the Qwen3.5 guide says changing temperature alone doesn't switch modes, and it suggests holding sampling fixed and changing only `enable_thinking` to isolate the mode effect (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).
- Risk: changing mode and sampling together makes the comparison uninterpretable, which is exactly the kind of confound that wastes a night of runs.

## Suggested first command shape, to sweep from

This shape combines the starting points above. It isn't a tested T4 config, and the `--n-cpu-moe` value is the first thing to sweep.

```bash
llama-server -m model-Q4.gguf -ngl all --n-cpu-moe 32 -fa on -c 32768 -b 1024 -ub 256 --jinja --reasoning off --host 127.0.0.1 --port 8080
```

For Qwen3.5, replace `--reasoning off` with `--chat-template-kwargs '{"enable_thinking":false}'` as a single change, per section C1 (https://docs.bswen.com/blog/2026-03-24-qwen35-thinking-mode-parameters/, read 2026-12-14).
