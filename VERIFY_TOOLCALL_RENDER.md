# Verify toolcall observation rendering (MUSE QUEUE 9, job 1)

Verdict: the gap left in queue 8 `VERIFY_METER_VARS.md` is closed. The
function `format_toolcall_observation_messages` doesn't drop
`template_vars`. It renders `observation_template` once per action with
`output` plus every entry in `template_vars`, using Jinja2
`StrictUndefined`. So `n_model_calls` and `elapsed_seconds` reach the
observation template, and a misspelled variable name in the template
isn't silently blank, it raises. That's source reading only, so the
meter is still UNTESTED until a live run shows it.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/utils/actions_toolcall.py
  The file itself, on `main`. I didn't see a commit hash or tag on the
  opened page, so I'm not supplying one and the result isn't pinned.
- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
  The agent class that builds `template_vars` and passes it in.
- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/litellm_model.py
  The model class that forwards `template_vars` to the function above.
- NOT OPENED: the text based variant in `actions_text.py` and the
  responses API variant. If a config uses one of those instead of the
  toolcall path, this file doesn't verify its rendering hop.

## The rendering line, quoted

The signature and the render call, quoted as opened (the page flattens
some line breaks, so I've kept the wording and punctuation and put
each statement on its own line):

```python
def format_toolcall_observation_messages(
    *,
    actions: list[dict],
    outputs: list[dict],
    observation_template: str,
    template_vars: dict | None = None,
    multimodal_regex: str = "",
) -> list[dict]:
    """Format execution outputs into tool result messages."""
    not_executed = {"output": "", "returncode": -1, "exception_info": "action was not executed"}
    padded_outputs = outputs + [not_executed] * (len(actions) - len(outputs))
    results = []
    for action, output in zip(actions, padded_outputs):
        content = Template(observation_template, undefined=StrictUndefined).render(
            output=output, **(template_vars or {})
        )
```

Three things follow from that one call:

1. `output` is always available, and it's the dict for that one
   action, so `output.output`, `output.returncode`, and
   `output.exception_info` work the way the queue 6 template assumes.
2. Everything in `template_vars` is unpacked next to it, so the meter
   variables are available by their plain names.
3. `StrictUndefined` means a name that isn't in `output` or
   `template_vars` raises at render time instead of rendering empty.
   Queue 8 couldn't claim a failure mode for a missing meter variable.
   Now it can, for this path at least: it would be a hard error, not a
   blank meter.

One edge worth knowing: if `template_vars` ever contained a key named
`output`, the unpacking would collide with the explicit `output=`
argument and Python would raise. Nothing in the opened agent code puts
an `output` key in there, so that's a theoretical footgun, not a live
one. It's UNVERIFIED whether any other caller passes such a key.

## How the variables get there

The opened agent source builds the dict and hands it over, quoted as
opened:

```python
    def execute_actions(self, message: dict) -> list[dict]:
        """Execute actions in message, add observation messages, return them."""
        outputs = [self.env.execute(action) for action in message.get("extra", {}).get("actions", [])]
        return self.add_messages(*self.model.format_observation_messages(message, outputs, self.get_template_vars()))
```

And `get_template_vars` in the same file includes the meter names,
quoted as opened:

```python
                "n_model_calls": self.n_calls,
                "model_cost": self.cost,
                "elapsed_seconds": int(time.time() - self._start_time),
```

The opened litellm model class forwards them unchanged, quoted as
opened:

```python
        return format_toolcall_observation_messages(
            actions=actions,
            outputs=outputs,
            observation_template=self.config.observation_template,
            template_vars=template_vars,
            multimodal_regex=self.config.multimodal_regex,
        )
```

So the full chain is now verified end to end by source reading: agent
dict, model forwarding, Jinja render with `output` plus the dict.

## What this doesn't prove

- It doesn't prove the values are what you'd expect on a real run.
  Queue 8 already noted `elapsed_seconds` counts from agent
  construction, and that the first observation should read `calls=1`.
  Both are still inferences from code order, UNTESTED.
- It doesn't cover the text based or responses API observation paths,
  which weren't opened.
- It doesn't pin a version. All three files were read on `main` as
  crawled Dec 14, 2026, with no commit hash visible.
