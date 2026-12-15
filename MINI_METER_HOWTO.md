# Mini meter howto

Date accessed for every opened page below: Dec 14, 2026. I haven't run this config, so treat the YAML as UNTESTED until you've tried it on one cheap task. It doesn't need a code patch for the basic meter, though.

## Short answer

Yes, you can add a per step meter with YAML only. You'd put the meter line at the end of `model.observation_template`, because that's the template that turns each command result into the next observation. The current docs show `observation_template` under `model:` in the default `mini.yaml` style config, with `output.returncode`, `output.output`, and `output.exception_info` available inside it [1][2].

The variables you need already exist. In `src/minisweagent/agents/default.py` on GitHub main, `DefaultAgent.get_template_vars()` merges the agent config, the environment template vars, the model template vars, and then adds `n_model_calls`, `model_cost`, and `elapsed_seconds` [3]. The same three names show up in a shipped benchmark config: its observation template uses `step_limit - n_model_calls` for steps left and `wall_time_limit_seconds - elapsed_seconds` for time left [4]. That's the strongest proof you've got that they'll render inside an observation, not just in the system prompt.

## (a) One extra line on every observation, YAML only

Copy your working config, keep its existing `model.observation_template` body, and append one meter line after it. Don't replace the whole template with only the meter, or you'll lose the return code and output. A minimal shape, using the JSON style body from the docs, looks like this:

```yaml
agent:
  step_limit: 50
  cost_limit: 3.0
  wall_time_limit_seconds: 1800

environment:
  timeout: 60

model:
  observation_template: |
    {%- if output.output | length < 10000 -%}
    {
      "returncode": {{ output.returncode }},
      "output": {{ output.output | tojson }}
      {%- if output.exception_info %}, "exception_info": {{ output.exception_info | tojson }}{% endif %}
    }
    {%- else -%}
    {
      "returncode": {{ output.returncode }},
      "output_head": {{ output.output[:5000] | tojson }},
      "output_tail": {{ output.output[-5000:] | tojson }},
      "elided_chars": {{ output.output | length - 10000 }},
      "warning": "Output too long."
      {%- if output.exception_info %}, "exception_info": {{ output.exception_info | tojson }}{% endif %}
    }
    {%- endif %}
    [meter] call {{ n_model_calls }}{% if step_limit > 0 %} of {{ step_limit }}, {{ step_limit - n_model_calls }} left{% endif %} | cost ${{ "%.4f" | format(model_cost) }}{% if cost_limit > 0 %} of ${{ cost_limit }}{% endif %} | elapsed {{ elapsed_seconds }}s{% if wall_time_limit_seconds > 0 %}, {{ wall_time_limit_seconds - elapsed_seconds }}s left{% endif %}
```

Notes that matter:

- It isn't a step counter in the abstract. It's `n_model_calls`, and the agent increments it before each model query, then formats the observation after executing that response's actions [3]. So the first observation should normally say call 1. If a response carries more than one action, you may get more than one observation for the same call number. I haven't verified that edge case live, so it's UNVERIFIED.
- `model_cost` is the agent's running cost total. The agent adds each message's `extra.cost` to it after the query [3]. If your model class doesn't price calls, or cost tracking is set to ignore errors, this can sit at zero. The LiteLLM model code I opened returns `{"cost": cost}` and can fall back to `0.0` when cost tracking is set to ignore errors [5].
- `elapsed_seconds` is integer seconds since the agent object was created, computed as `int(time.time() - self._start_time)` [3]. It isn't time since the first token, and it doesn't include time before agent construction.
- Steps left and seconds left aren't separate variables. You'd compute them in Jinja from the config values, exactly as the shipped ProgramBench config does [4]. If a limit is `0`, the guard in the snippet stops you printing a nonsense negative remainder. In `AgentConfig`, `step_limit` defaults to `0`, `cost_limit` defaults to `3.0`, and `wall_time_limit_seconds` defaults to `0`, with `0` meaning no wall clock limit [3]. The query method only raises the limit exceptions when the configured limit is greater than zero [3].
- There's no token count variable in `get_template_vars()` in the source I opened [3]. So a YAML only meter can't honestly show cumulative tokens, context size, or tokens left. Don't invent a variable name for that. If you need tokens in the meter, that part does need code, and the smallest patch is at the end of this file, marked UNTESTED.

### Template variables I actually saw

From `DefaultAgent.get_template_vars()` in the opened source [3]:

- `n_model_calls`: model calls made so far.
- `model_cost`: running cost total.
- `elapsed_seconds`: integer elapsed seconds.
- Every field from the agent config, because the method merges `self.config.model_dump()`. That includes `system_template`, `instance_template`, `step_limit`, `cost_limit`, `wall_time_limit_seconds`, `max_consecutive_format_errors`, and `output_path` as defined in `AgentConfig` [3]. Subclasses can add more fields, so this list isn't exhaustive for every agent class.
- Environment template vars, from `self.env.get_template_vars()`, and model template vars, from `self.model.get_template_vars()` [3]. For the LiteLLM model I opened, `get_template_vars()` returns its config dump, so keys such as `model_name` and `model_kwargs` are in there [5]. I didn't open every environment class, so I won't list environment variables beyond what the docs name.
- Extra vars passed to `run()`, including `task`, because `run()` stores `{"task": task, **kwargs}` in `extra_template_vars` [3].

From the YAML docs page I opened [1]:

- Agent config variables, with `step_limit` and `cost_limit` given as examples.
- Environment config variables, with `cwd` and `timeout` given as examples.
- Variables passed to `run()`, by default only `task`.
- `output`, the result of the last action execution, in observation style templates.
- Environment variables for `LocalEnvironment` only, per the docs. I didn't open the linked discussion, so details there are NOT OPENED.

In the default config example, `instance_template` also uses `{{system}}`, `{{release}}`, `{{version}}`, and `{{machine}}` inside a system information block [1][2]. Those names are in the opened config text, but I didn't trace which class supplies each one, so treat their source as UNVERIFIED.

One caution: the docs page's prose list doesn't name `n_model_calls`, `model_cost`, or `elapsed_seconds`. The source does [3], and a shipped config uses two of the three in its observation template [4]. I'd trust the source over the prose, but I'd still smoke test it, because templates render with `StrictUndefined` in the agent source [3]. That means a misspelled variable won't quietly render as blank. It'll fail.

## (b) One sentence in the system or instance template

Edit the string under `agent.system_template` or `agent.instance_template` in your YAML copy and add the sentence there. Those are the two keys in the default config [1][2], and `AgentConfig` describes `system_template` as the first message and `instance_template` as the first user message specifying the task [3].

Two practical points:

- You can't append to a template with a tiny override fragment and expect string concatenation. The `mini` run script merges config specs recursively, and a later `agent.system_template` value is still one string value in that merge [2]. So your override file needs the full replacement template text, with your sentence added, unless your own runner does something smarter. I haven't tested a partial override, so don't rely on one.
- Both templates render once, at the start of `run()`, before the loop [3]. So a sentence there can state the limits, for example using `{{ step_limit }}` if you've set it, but it can't act as a live meter. At render time `n_model_calls` and `elapsed_seconds` won't have moved yet. Put the live line in the observation template, as above, and put only the explanation of the meter in the system or instance template.

Example sentence to add to `agent.instance_template`, after the task text:

```text
After each command you'll see a meter line with calls used, calls left, cost so far, and elapsed seconds, so pace your work against those numbers.
```

That's my wording, not a quote, and it's UNTESTED with any particular model.

## (c) Exact limit keys in the version I read

- Step limit: `agent.step_limit`. Default in `AgentConfig` is `0` [3]. The default `mini.yaml` example sets `step_limit: 0` [2], and the SWE-bench example sets `step_limit: 250` [6]. The check is `0 < step_limit <= n_calls` before a query, so `0` disables it [3].
- Cost limit: `agent.cost_limit`. Default in `AgentConfig` is `3.0` [3]. The default `mini.yaml` example sets `cost_limit: 3.` [2]. The check is `0 < cost_limit <= cost` before a query, so `0` disables it in that check [3]. The `mini` CLI also has `-l` and `--cost-limit`, described as setting `0` to disable, in the run script shown in the docs [2].
- Command timeout: `environment.timeout`. The YAML docs name `timeout` as an environment config variable [1]. The SWE-bench example config sets `environment.timeout: 60` with `cwd: "/testbed"` and a Docker environment class [6]. The ProgramBench example sets `environment.timeout: 180` [4]. The default `mini.yaml` example I opened doesn't set `environment.timeout` at all [2], and I didn't open the environment class source that defines its default, so the built in default value is NOT OPENED here. Don't quote a default from this file.
- Wall clock limit: `agent.wall_time_limit_seconds`. Default in `AgentConfig` is `0`, and its docstring says `0` means no limit [3]. The ProgramBench example sets it to `21600` under `agent:` [4]. The check runs before a query and raises `TimeExceeded` when the limit is positive and elapsed time has reached it [3]. Because it's checked at query boundaries, a single long command can run past it until the next query check. That's my reading of the opened code, not a tested claim.
- Related, but not asked: `agent.max_consecutive_format_errors`, default `3` in `AgentConfig` [3].

There's also a global limit route for batch runs. The SWE-bench docs say you can set `MSWEA_GLOBAL_CALL_LIMIT` and `MSWEA_GLOBAL_COST_LIMIT` as environment variables or global config [6]. I didn't open the global configuration page, so how those interact with per run limits is NOT OPENED.

## (d) Trajectory and token usage after a run

The agent saves a JSON trajectory when `agent.output_path` is set. `AgentConfig.output_path` is described as the path to save the trajectory to [3]. In `run()`, the agent calls `self.save(self.config.output_path)` in a `finally` block each loop iteration, so it rewrites the file as the run progresses, not only at the end [3]. `save()` writes `json.dumps(data, indent=2)` and creates parent directories [3].

For the `mini` CLI, the docs' run script sets the default output file to `last_mini_run.traj.json` in the global config directory, exposes `-o` and `--output` as the output trajectory file, and passes it through as `agent.output_path` [2]. The usage prose also says `mini` saves the full history of your last run to your global config directory and prints that directory path at startup [2]. I didn't open a page that gives the exact global config directory path on each operating system, so that path is NOT OPENED. Read it from the startup output or set `-o` yourself.

What's inside, from `serialize()` in the opened source [3]:

- `info.model_stats.api_calls`: the call count, from `self.n_calls`.
- `info.model_stats.instance_cost`: the running cost total, from `self.cost`.
- `info.config.agent`: the agent config dump, plus `info.config.agent_type`.
- `info.mini_version`: the package version string, from `__version__`.
- `info.exit_status` and `info.submission`: taken from the last message's `extra` dict.
- `messages`: the full message list.
- `trajectory_format`: the string `mini-swe-agent-1.1` in the source I opened.
- Model and environment serialization merged in. For the LiteLLM model, that adds `info.config.model` and `info.config.model_type` [5].

For tokens, be careful. I didn't see a top level token total in `serialize()` [3], and `info.model_stats` only carries cost and call count there. Per call token usage, if you can get it, lives inside each assistant message. In the LiteLLM model code I opened, a successful query stores `extra.actions`, `extra.response` as the full response dump, `extra.cost`, and `extra.timestamp` on the message [5]. On a format error it also persists the response and cost into the error message's `extra`, with a comment saying model query implementations must persist both [5].

So your reader should do this:

1. Read `info.model_stats.api_calls` for steps in the model call sense, and `info.model_stats.instance_cost` for total cost.
2. Walk `messages`, pick the assistant messages, and read `extra.cost` and `extra.timestamp` per call.
3. For tokens, inspect `extra.response` and pull whatever usage object your provider returned. The exact field names inside that response weren't shown in the source I opened, because it's a provider response dump, so any specific token field path is UNVERIFIED until you've looked at one real trajectory from your own setup. Don't write a parser that assumes a field name you haven't seen in your own file.
4. Count observations separately if you need command count, since one model call can in principle carry more than one action. The agent executes every action in `message.extra.actions` and formats observation messages from the outputs [3]. Whether your model class ever emits more than one action per call is UNVERIFIED here.

If cost shows as zero for a local or unpriced model, that's consistent with the LiteLLM code path I opened when cost tracking ignores errors [5]. In that case `model_cost` in the meter and `instance_cost` in the trajectory won't tell you anything about tokens. You'd need the per message response usage, or the patch below.

## (e) Version I read

I read the `latest` docs and the `main` branch source linked from them, accessed Dec 14, 2026 [1][2][3]. The docs pages I opened don't print a release number, and I didn't open an official release page that states the current release, so the current release number is NOT OPENED in this file.

The one concrete mini-swe-agent version number I did read in an opened source is `2.4.6`, pinned as the mini-swe-agent baseline in the Freehand paper's benchmark table, which I opened for the companion job [7]. That's evidence about what that paper ran. It isn't proof that `2.4.6` is the newest release on Dec 14, 2026, and I won't claim that it is.

What I can pin down from opened source is the trajectory format string `mini-swe-agent-1.1` in `serialize()` [3], and the config shape with `model.observation_template` rather than an agent level observation template [1][2]. If your installed package still expects the older shape, your config won't match this file, so check `info.mini_version` in a trajectory or your package version before you trust the keys above. That check is on you, because I haven't run your install.

## Smallest code patch if you need tokens in the meter, UNTESTED

You don't need this for calls, cost, or elapsed time. You'd only need it for cumulative tokens or context size, which aren't in `get_template_vars()` in the opened source [3].

UNTESTED diff sketch against `src/minisweagent/agents/default.py`. It assumes each assistant message's `extra.response` contains a usage dict with `prompt_tokens` and `completion_tokens`. That assumption is UNVERIFIED, because the opened model code stores the provider response dump without naming its fields [5]. Check one real trajectory first and adjust the field names to what you actually see.

```diff
--- a/src/minisweagent/agents/default.py
+++ b/src/minisweagent/agents/default.py
@@
     def get_template_vars(self, **kwargs) -> dict:
+        total_in = 0
+        total_out = 0
+        for msg in self.messages:
+            usage = (msg.get("extra", {}).get("response", {}) or {}).get("usage", {}) or {}
+            total_in += usage.get("prompt_tokens", 0) or 0
+            total_out += usage.get("completion_tokens", 0) or 0
         return recursive_merge(
             self.config.model_dump(),
             self.env.get_template_vars(),
             self.model.get_template_vars(),
             {
                 "n_model_calls": self.n_calls,
                 "model_cost": self.cost,
                 "elapsed_seconds": int(time.time() - self._start_time),
+                "total_input_tokens": total_in,
+                "total_output_tokens": total_out,
             },
             self.extra_template_vars,
             kwargs,
         )
```

Then your meter line can add `in {{ total_input_tokens }} out {{ total_output_tokens }}`. This is UNTESTED, it rescans the message list on every render, and it'll silently report zero if your provider uses different usage field names. It also can't give you current context size, because that's the size of the next request, not the sum of past prompt tokens. Don't label the sum as context size.

## Sources opened

All accessed Dec 14, 2026.

1. YAML configuration docs. https://mini-swe-agent.com/latest/advanced/yaml_configuration/
2. `mini` usage docs, including the default config and run script. https://mini-swe-agent.com/latest/usage/mini/
3. Default agent source on GitHub main. https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
4. ProgramBench docs, including a config whose observation template uses the meter variables. https://mini-swe-agent.com/latest/usage/programbench/
5. LiteLLM model source on GitHub main. https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/models/litellm_model.py
6. SWE-bench docs, including an example config with `environment.timeout`. https://mini-swe-agent.com/latest/usage/swebench/
7. Freehand paper HTML, version 1, for the pinned mini-swe-agent version in its benchmark table. https://arxiv.org/html/2612.02442v1

NOT OPENED: the global configuration page, the environment class sources that define the default command timeout, any official release page stating the current mini-swe-agent release number, and the discussion linked from the YAML docs about environment variables. I haven't run mini-swe-agent for this job, so every config snippet above is UNTESTED.
