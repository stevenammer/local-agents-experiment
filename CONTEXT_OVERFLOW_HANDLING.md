# Context overflow handling (MUSE QUEUE 9, job 3)

Verdict: neither side rescues an overlong prompt. llama-server
rejects it, mini-swe-agent treats the resulting error as fatal, and
there's no history trimming or summarization option in the agent code
that was opened. The only built in size control is per observation,
through the `observation_template` in config, which caps how much of
one command's output enters the history. It doesn't shrink what's
already there. And `--context-shift` doesn't fix this failure mode,
because it covers generation running past the end of the window, not
a prompt that arrives too long.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/litellm_model.py
- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/utils/retry.py
- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/models/local_models/
  It reproduces the litellm model class and a config with an
  observation template that truncates long output.
- OPENED Dec 14, 2026:
  https://raw.githubusercontent.com/ggml-org/llama.cpp/b11406/tools/server/README.md
  That's the official server README at build tag b11406, so flag
  defaults quoted from it are pinned to that tag, not to whatever
  build a given run used.
- OPENED Dec 14, 2026, secondary source, not official:
  https://www.bigiron.cc/guides/llama-server-400-context-exceeded-trimming-chat-history-client-side
  It reports tests against a llama.cpp build from Nov 1, 2026. The
  overflow error type below comes from this page, because the opened
  official README doesn't document that error.
- NOT OPENED: the llama.cpp server source, the litellm source, and the
  rest of the mini-swe-agent repo beyond the files above. Claims that
  depend on those are marked UNVERIFIED.

## mini-swe-agent: fatal, no retry, exit status is the exception name

The litellm model class lists `ContextWindowExceededError` as an abort
exception. Quoted as opened:

```python
    abort_exceptions: list[type[Exception]] = [
        litellm.exceptions.UnsupportedParamsError,
        litellm.exceptions.NotFoundError,
        litellm.exceptions.PermissionDeniedError,
        litellm.exceptions.ContextWindowExceededError,
        litellm.exceptions.AuthenticationError,
        KeyboardInterrupt,
    ]
```

That list feeds the retry wrapper in `query`, quoted as opened:

```python
        for attempt in retry(logger=logger, abort_exceptions=self.abort_exceptions):
            with attempt:
                response = self._query(self._prepare_messages_for_api(messages), **kwargs)
```

And the retry helper only retries exceptions that aren't in the abort
list. Quoted as opened:

```python
        retry=retry_if_not_exception_type(tuple(abort_exceptions)),
```

So a context window error isn't retried at the model layer. It
propagates into the agent loop, where it isn't a `FormatError` or an
`InterruptAgentFlow`, so it lands in the generic handler. Quoted as
opened:

```python
            except Exception as e:
                self.handle_uncaught_exception(e)
                raise
```

The handler records an exit message before the re-raise. Quoted as
opened:

```python
    def handle_uncaught_exception(self, e: Exception) -> list[dict]:
        return self.add_messages(
            self.model.format_message(
                role="exit",
                content=str(e),
                extra={
                    "exit_status": type(e).__name__,
                    "submission": "",
                    "exception_str": str(e),
                    "traceback": traceback.format_exc(),
                },
            )
        )
```

So the trajectory's `exit_status` is the exception class name, which
is `ContextWindowExceededError` when litellm raises that class, the
submission is empty, and the exception still propagates to whoever
called `run`. The trajectory gets saved in the loop's `finally`
block, so the record exists even though the call raises.

One link in that chain is UNVERIFIED: whether litellm maps
llama-server's HTTP 400 overflow response onto
`litellm.exceptions.ContextWindowExceededError`, or onto some other
exception type, when the provider is a local OpenAI compatible
endpoint. The litellm source wasn't opened. If it maps to a generic
error instead, the exit status would be that class name, and the retry
wrapper might retry it up to its attempt cap before giving up, since
only the listed abort types skip retry. That distinction matters for
reading overflow trajectories, and it's the first thing to check
against a real one.

## llama-server: rejects the prompt, doesn't truncate it

The secondary source opened for this job reports the server's answer
to an overlong prompt, quoted as opened:

> **The server rejects, it doesn't truncate.** Once the prompt reaches
> the context size, you get HTTP 400 with
> `"type": "exceed_context_size_error"`, plus `n_prompt_tokens` and
> `n_ctx` in the body. Nothing is processed.

And the message shape, quoted as opened:

> "message": "request (4119 tokens) exceeds the available context
> size (4096 tokens), try increasing it",
>
> "type": "exceed_context_size_error", "n_prompt_tokens": 4119,
> "n_ctx": 4096

Those numbers are that page's test values, not a general constant.
The same page says the check triggers when the prompt token count
reaches the context size, so a prompt exactly filling the window is
rejected too. The server source wasn't opened, so the exact
comparison is UNVERIFIED from primary source, and the error type
itself rests on this one secondary report plus search results that
weren't opened.

The official README that was opened sets the window size, quoted as
opened:

> | `-c, --ctx-size N` | size of the prompt context (default: 0, 0 =
> loaded from model) |

## The two flags people reach for

`--context-shift`, quoted from the opened official README:

> | `--context-shift, --no-context-shift` | whether to use context
> shift on infinite text generation (default: disabled) |

The help text says it plainly: it's about generation, not prompts.
The secondary source reports testing it against a growing chat and
getting the identical overflow error, quoted as opened:

> **`--context-shift` doesn't help with this.** It applies to
> generation running past the end of the context, not to prompts.

So enabling it won't save a run whose history has outgrown the
window. It only helps a single reply that generates past the end.

`--cache-reuse`, quoted from the opened official README:

> | `--cache-reuse N` | min chunk size to attempt reusing from the
> cache via KV shifting, requires prompt caching to be enabled
> (default: 0) |

That's a speed feature. It lets the server reuse cached chunks when a
prompt changes in the middle, which is what history trimming does to a
prompt. It doesn't make an overlong prompt fit, and it's off by
default. It only becomes relevant if the client starts trimming
history itself and wants the reprocessing cost back down.

## Is there built in history trimming or summarization?

Not in the code that was opened. The evidence:

- `AgentConfig` in the opened `default.py` has fields for templates,
  step limit, cost limit, wall time limit, consecutive format errors,
  and output path. There's no trimming, summarization, or context
  budget field.
- The message list only grows. `add_messages` extends it, quoted as
  opened:

```python
    def add_messages(self, *messages: dict) -> list[dict]:
        self.logger.debug(messages) # set log level to debug to see
        self.messages.extend(messages)
        return list(messages)
```

- The one place messages are prepared for the API doesn't drop any.
  Quoted as opened:

```python
    def _prepare_messages_for_api(self, messages: list[dict]) -> list[dict]:
        prepared = [{k: v for k, v in msg.items() if k != "extra"} for msg in messages]
        prepared = _reorder_anthropic_thinking_blocks(prepared)
        return set_cache_control(prepared, mode=self.config.set_cache_control)
```

It strips the `extra` key, reorders thinking blocks, and sets cache
control markers. Nothing is removed or summarized.

The one real size control is per observation, in config. The opened
local models page shows a template that passes output under a length
threshold and otherwise sends head, tail, and an elided count. Quoted
as opened, trimmed to the deciding lines:

```
    {%- if output.output | length < 10000 -%}
      "output": {{ output.output | tojson }}
    {%- else -%}
      "output_head": {{ output.output[:5000] | tojson }},
      "output_tail": {{ output.output[-5000:] | tojson }},
      "elided_chars": {{ output.output | length - 10000 }},
      "warning": "Output too long."
    {%- endif -%}
```

That's a cap on each new observation, not on the accumulated history.
With enough steps, capped observations still add up past any window,
which matches the overflow pattern in the queue text. Tightening that
threshold buys steps, it doesn't remove the ceiling.

Scope note: the whole repo wasn't searched, so "no trimming option"
means none in the agent, model, and retry files opened here, and none
in the config reproduced on the local models page. A subclass or an
unopened config could still do it. UNVERIFIED beyond those files, and
UNTESTED, since nothing here was run.
