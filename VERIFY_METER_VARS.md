# Verify meter variables (MUSE QUEUE 8, job 1)

Verdict: both queue 7 meter names are real. `n_model_calls` and
`elapsed_seconds` don't need renaming, so `mini_F1_meter_v2.yaml`
keeps the queue 7 meter line exactly and only replaces the header
that flagged the names as unverified. Nothing here has been run, so
the config stays UNTESTED.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
  That's the agent class source on `main`. I didn't see a commit
  hash or tag on the opened page, so I'm not supplying one and the
  result isn't pinned.
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/models/local_models/
  It reproduces the complete litellm model class, including its
  `format_observation_messages` method.
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/reference/environments/local/
  It reproduces the local environment class and its config fields.
- NOT OPENED: the body of `format_toolcall_observation_messages` in
  `src/minisweagent/models/utils/actions_toolcall.py`. Search
  results showed its call sites, but I didn't open the file itself,
  so the last rendering hop is UNVERIFIED. See the gap section
  below. Don't read this file as proof of that hop.

## The variables, quoted

`DefaultAgent.get_template_vars` in the opened agent source builds
the template variable dict. The relevant lines, quoted as opened:

```python
    def get_template_vars(self, ** kwargs) -> dict:

        return recursive_merge(

            self.config.model_dump(),

            self.env.get_template_vars(),

            self.model.get_template_vars(),

{

                "n_model_calls": self.n_calls,

                "model_cost": self.cost,

                "elapsed_seconds": int(time.time() - self._start_time),

            },

            self.extra_template_vars,

            kwargs,

        )
```

So the exact names are `n_model_calls` and `elapsed_seconds`, just
as queue 7 guessed. There's also a `model_cost` variable in the
same dict. The F1 meter doesn't use it, and this job doesn't add
it, because doc30 job 1 asks for verified names only and the F1
change is meant to stay a single meter line.

## How they reach the observation template

The opened agent source passes those variables into the model when
it formats observations. Quoted as opened:

```python
    def execute_actions(self, message: dict) -> list[dict]:

        """Execute actions in message, add observation messages, return them."""

        outputs = [self.env.execute(action) for action in message.get("extra", {}).get("actions", [])]

        return self.add_messages(* self.model.format_observation_messages(message, outputs, self.get_template_vars()))
```

The opened local models page reproduces the litellm model class
forwarding them onward. Quoted as opened:

```python
    def format_observation_messages(

        self, message: dict, outputs: list[dict], template_vars: dict | None = None

    ) -> list[dict]:

        """Format execution outputs into tool result messages."""

        actions = message.get("extra", {}).get("actions", [])

        return format_toolcall_observation_messages(

            actions=actions,

            outputs=outputs,

            observation_template=self.config.observation_template,

            template_vars=template_vars,

            multimodal_regex=self.config.multimodal_regex,

        )
```

### The gap that stays UNVERIFIED

I didn't open `format_toolcall_observation_messages` itself, so I
can't quote the line that renders `observation_template` with
`template_vars` plus `output`. The chain is verified up to its
doorstep: the agent builds the dict, the model class forwards it
with the template, and the queue 6 template already relies on
`output.output`, `output.returncode`, and
`output.exception_info` arriving the same way. It would be odd for
the function to drop `template_vars`, but odd isn't proof. A single
live run, or opening that one file, closes it. Until then the meter
is verified by source reading, not by execution, and it's UNTESTED.

One related note: the opened agent source renders the system and
instance templates with strict undefined checking, quoted as
opened:

```python
    def _render_template(self, template: str) -> str:

        return Template(template, undefined = StrictUndefined).render(** self.get_template_vars())
```

That's the agent's own rendering path, not the observation path, so
it doesn't prove what happens if an observation variable is
missing. I'm not claiming a failure mode for the meter line.

## What the values mean

- `n_model_calls` is `self.n_calls`. The opened source starts it at
  zero in the constructor (`self.n_calls = 0`) and increments it in
  `query` before the model call (`self.n_calls += 1`, then
  `message = self.model.query(self.messages)`). So the first
  observation after the first model call should read `calls=1`, if
  the rendering hop works as expected. That's an inference from the
  quoted order, not a run result, so it's UNTESTED.
- `elapsed_seconds` is whole seconds since `self._start_time`,
  which the constructor sets with `self._start_time = time.time()`.
  That's agent construction time, not the moment `run` is called.
  If there's a gap between building the agent and starting the
  task, the meter includes it. The queue 7 wording "elapsed
  seconds" is still accurate, but it isn't purely task time.
- Neither value is a token count. There's no token variable in the
  quoted dict, which matches the queue 7 decision to keep tokens
  out of the meter.

## Bonus check: the F0 limit keys

Queue 7 also flagged `agent.step_limit`,
`agent.wall_time_limit_seconds`, and `environment.timeout` as
unverified names. The opened sources settle the names:

- `AgentConfig` in the opened agent source has
  `step_limit: int = 0` and `wall_time_limit_seconds: int = 0`,
  with docstrings "Maximum number of steps the agent can take."
  and "Stop agent after this many seconds of wall-clock time. 0
  means no limit."
- `LocalEnvironmentConfig` in the opened environment reference has
  `timeout: int = 30`, alongside `cwd` and `env`.

The F0 values (60, 1800, 120) are still owner choices from doc29,
not source defaults, and whether they're good values is UNTESTED.
Only the key names and placements are verified now.

## What changed in mini_F1_meter_v2.yaml

- The body is byte identical to queue 7 `mini_F1_meter.yaml` from
  the `agent:` line down, including the meter line
  `[meter] calls={{ n_model_calls }} elapsed_seconds={{ elapsed_seconds }}`.
- Only the comment header changed. It now records the opened source
  instead of warning that the names are unverified, and it keeps
  the UNTESTED flag because the config still hasn't been run.
