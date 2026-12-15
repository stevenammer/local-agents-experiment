# Step limit, cost limit, and command timeout in mini-swe-agent

Date accessed for every opened page below: Dec 14, 2026. I didn't run mini-swe-agent for this job, so every snippet here is UNTESTED on your install. I read the `latest` docs and the `main` branch source linked from them, which is the same basis as MINI_METER_HOWTO.md, so this file doesn't contradict that one. It does close one gap that file left open: the default command timeout, which is now verified below. The current release number is still NOT OPENED, because none of the pages I opened for this job prints one.

## Short answer

You've got four separate guards, and they don't do the same job:

- `agent.step_limit` caps model calls. It's your real guard with a local model.
- `agent.cost_limit` caps priced cost. With your local model it almost certainly never fires, for reasons spelled out below.
- `agent.wall_time_limit_seconds` caps total run time, but it's only checked between model calls, so it can't interrupt a call or a command that's already running.
- `environment.timeout` caps one bash command. When it fires, the command is killed and the model gets an observation saying so. The run doesn't end.

Set all four anyway. Steps and wall time stop a stuck agent, the command timeout stops a stuck command, and the cost limit is a backstop that only matters if you ever point the same config at a priced endpoint.

## The exact keys, where I saw them, and the defaults

### `agent.step_limit`, default `0` (off)

`AgentConfig` in `src/minisweagent/agents/default.py` on GitHub main defines `step_limit: int = 0` with the docstring "Maximum number of steps the agent can take" [1]. The default config example in the YAML docs sets `step_limit: 0` under `agent:` [2]. The check in `query()` is `0 < step_limit <= n_calls`, so `0` disables it and a positive value is a hard cap on model calls [1]. Note that it counts model calls (`n_calls`), not commands, so if one response ever carries more than one action, commands can outnumber steps. Whether your model class does that is UNVERIFIED here.

### `agent.cost_limit`, default `3.0`

Same class, same file: `cost_limit: float = 3.0`, docstring "Stop agent after exceeding (!) this cost" [1]. The YAML docs example sets `cost_limit: 3.` under `agent:` [2]. The check is `0 < cost_limit <= cost`, run before the next query, so `0` disables it and the run can overshoot the limit by at most the cost of the last completed call, because the check happens before spending, not during [1]. That overshoot point is my reading of the opened code, not a tested claim.

### `agent.wall_time_limit_seconds`, default `0` (off)

Same class again: `wall_time_limit_seconds: int = 0`, docstring "Stop agent after this many seconds of wall-clock time. 0 means no limit" [1]. The check compares elapsed time since the agent object was created against the limit, before each query [1]. Two consequences follow from where the check sits, and both are code reading, not live tests: a single long model generation can run past the limit, and a single long command can too, because neither gets interrupted mid-flight. The command timeout below is what bounds the command half of that.

### `environment.timeout`, default `30` seconds for the local environment

This is the one MINI_METER_HOWTO.md left as NOT OPENED, so here's the receipt. `LocalEnvironmentConfig` in `src/minisweagent/environments/local.py` on GitHub main defines `timeout: int = 30`, alongside `cwd` and `env` [3]. The YAML docs name `timeout` as an environment config variable, with `cwd` as the other example [2]. So the key is `environment.timeout`, it's in seconds, and the built-in default for the local environment is 30.

Caveats, because they matter:

- That default is verified for `LocalEnvironment` only. I didn't open the Docker or other environment classes for this job, so their defaults are NOT OPENED and may differ. If you run in a container, check that class before you trust 30.
- Don't set it to `0` hoping that means "no timeout". In `execute()`, the effective timeout is `timeout or self.config.timeout`, and that value goes straight into `process.communicate(timeout=...)` [3]. A config value of `0` would reach `communicate()` as `0`, which on my reading means it times out essentially immediately rather than never. That's UNVERIFIED live, but there's no code path in what I opened that treats `0` as off, unlike the agent limits above. If you want a long leash, set a large number, not zero.

### Related key you didn't ask about: `agent.max_consecutive_format_errors`, default `3`

It's in `AgentConfig` with the docstring "Exit after this many format errors in a row (0 = no limit)" [1]. With a local model that sometimes mangles tool calls, this is a fifth way a stuck run ends cleanly, and it's already on by default. I'd leave it at 3.

## What happens when each limit hits

### Step or cost limit: `LimitsExceeded`, run ends, trajectory saved

When the step or cost check fails, `query()` raises `LimitsExceeded` carrying an exit message with `exit_status: "LimitsExceeded"` and an empty submission [1]. In `run()`, that exception is caught as an `InterruptAgentFlow`, the exit message is appended to the message list, the trajectory is saved in a `finally` block, and the loop breaks because the last message has role `exit` [1]. I didn't open `exceptions.py` itself, so the class hierarchy is NOT OPENED directly, but the handling in `run()` plus the interactive agent's comments (below) leave little doubt about the behavior. `run()` then returns the exit message's `extra` dict, so a calling script gets `exit_status` and `submission` back rather than an unhandled exception [1]. What your specific runner or CLI does with that return value, including its process exit code, is NOT OPENED here. Don't assume a nonzero exit code signals a limited run until you've checked one; read `info.exit_status` in the trajectory instead, which `serialize()` fills from the last message [1].

One interactive wrinkle that could bite you: if you're running the `mini` CLI, you're probably on `InteractiveAgent`, not `DefaultAgent`. Its `query()` catches `LimitsExceeded` and, if stdin is an interactive terminal, prompts you for a new step limit and a new cost limit and then continues [4]. That's friendly at a keyboard and a hang risk in a script, except the code checks `sys.stdin.isatty()` first and re-raises cleanly when there's no terminal, with a comment saying that's exactly so unattended runs save the trajectory with a `LimitsExceeded` exit status instead of crashing on input [4]. So: unattended, it ends cleanly; at your keyboard, it asks. If you want it to just end at the keyboard too, that's a behavior you'd have to change or avoid, and how is UNVERIFIED here.

### Wall time limit: `TimeExceeded`, run ends, no prompt

The wall clock check raises `TimeExceeded` with `exit_status: "TimeExceeded"` and an empty submission [1]. `InteractiveAgent` deliberately re-raises this one without prompting, because raising step or cost limits can't lift a clock limit and prompting would loop forever [4]. Same trajectory handling as above: exit message appended, saved in the `finally`, loop breaks [1].

### Command timeout: observation returned, run continues

This one's different, and it's the answer to "observation or killed run": it's an observation. In `local.py`, `_run()` starts the command in its own session on POSIX, waits with `communicate(timeout=...)`, and on `subprocess.TimeoutExpired` kills the whole process group with `SIGKILL` (or `process.kill()` off POSIX), collects whatever output was produced, and re-raises `TimeoutExpired` carrying that partial output [3]. `execute()` catches every exception from `_run()`, including that one, and turns it into a normal output dict: `returncode: -1`, `output` set to the partial output, and `exception_info` set to a string starting "An error occurred while executing the command:" followed by the exception text [3]. That dict then goes through your `model.observation_template` like any other result, and since the default template includes `exception_info` when present, the model sees that the command timed out [2]. The loop carries on. Nothing about a command timeout ends the run by itself.

Two practical consequences, both reasoning from the opened code rather than live tests:

- A model that keeps retrying the same slow command will burn one step per retry until the step or wall limit stops it. The timeout alone won't save you from that loop, which is why you need the step limit too.
- Because the process group gets `SIGKILL` on POSIX, child processes the command spawned shouldn't be orphaned [3]. Whether that holds inside your Kaggle or Colab sandbox is UNVERIFIED here.

### Does the trajectory get saved when a limit hits?

Yes, if a path is set. `AgentConfig.output_path` is "Save the trajectory to this path" [1], and `run()` calls `self.save(self.config.output_path)` in a `finally` block on every loop iteration, so the file is rewritten as the run progresses and the final save includes the exit message [1]. If `output_path` isn't set, `save()` still serializes but writes nothing [1]. How the `mini` CLI sets that path by default was covered in MINI_METER_HOWTO.md (it passes an output file through as `agent.output_path`), and I didn't re-open the CLI source for this job, so treat that part as carried over, not re-verified.

## Does `cost_limit` do anything with your local model?

Almost certainly not, and here's the mechanism, from the local models docs page, which embeds the full LiteLLM model class [5]:

- `_calculate_cost()` asks LiteLLM to price the response, and if the computed cost is less than or equal to `0.0`, it raises a `ValueError` on purpose [5].
- If pricing fails for any reason, cost is set to `0.0`, and then either the error is re-raised as a `RuntimeError` (default mode) or swallowed, depending on `model.cost_tracking` [5].
- The docs tell local model users to either set `model.cost_tracking: "ignore_errors"` in the config or export `MSWEA_COST_TRACKING="ignore_errors"`, or else register the model in a LiteLLM registry file [5].
- The agent adds each message's `extra.cost` to its running total [1]. If every call prices at `0.0` under `ignore_errors`, the total never moves, `0 < cost_limit <= cost` never becomes true, and the cost limit is decorative.

So yes: for your setup, `step_limit` is the real guard, with wall time as the second guard. `cost_limit` only becomes real if you register fake prices for your local model in a LiteLLM registry, which the docs show how to do with `input_cost_per_token` and `output_cost_per_token` fields [5]. That's a legitimate trick if you want a token-ish budget instead of a step budget, since priced cost would then grow with tokens, but I haven't tested it and the registry format details beyond the example are NOT OPENED. My honest take: steps plus wall time are easier to reason about on a T4, and the fake-price route adds a moving part. Skip it unless step counts turn out to be a bad proxy for your runs.

One more warning that follows from the same code: if you haven't set `ignore_errors` and haven't registered the model, you don't get a silent zero, you get a `RuntimeError` on the first call [5]. If your runs already work, you've presumably handled this, but it's worth knowing which of the two routes you're on, because it decides whether `cost_limit` is inert or merely untested. That's a check only you can do on your config.

## Recommended values for your setup

These are recommendations, not sourced facts. They're sized for a slow local model on a free T4 where the scarce resource is session time, not dollars:

- `agent.step_limit: 50`. Enough for a real task with some flailing, low enough that a looping agent dies before it eats your session. If finished tasks keep landing near 50, raise it; if limited runs are all hopeless by step 20, lower it. The meter line from MINI_METER_HOWTO.md makes this visible per observation.
- `agent.wall_time_limit_seconds: 2700` (45 minutes). This is the guard that matches how you actually lose time. Remember it's checked between calls, so treat it as "no new call starts after 45 minutes", not "everything stops at 45:00".
- `environment.timeout: 120`. The default 30 is tight for test suites and builds, and a killed legitimate command costs you steps in retries. 120 still bounds a hung command to two minutes. If your tasks run genuinely long tests, 300 is defensible, but then one hung command can eat a tenth of your wall budget, so I'd start at 120 and only raise it on evidence.
- `agent.cost_limit: 3.0`. Leave the default. It's inert locally, and it's a real backstop if this config ever gets pointed at a priced endpoint by mistake. Setting it to `0` to "clean up" would remove that backstop for no benefit.
- `agent.max_consecutive_format_errors: 3`. Leave the default; don't disable it.

UNTESTED snippet, using only keys verified above. Merge it into your working config rather than replacing the file, because your templates and model settings live there too:

```yaml
agent:
  step_limit: 50
  cost_limit: 3.0
  wall_time_limit_seconds: 2700
  max_consecutive_format_errors: 3

environment:
  timeout: 120

model:
  cost_tracking: "ignore_errors"
```

The `model.cost_tracking` line is the exact key and value from the local models docs [5]. Only include it if that's the route you're on; if you've registered the model instead, leave it out.

## Flags and unverified items

- NOT OPENED: the current mini-swe-agent release number, `exceptions.py`, the Docker and other environment classes and their timeout defaults, the `mini` CLI's exit code behavior on a limited run, and any model call timeout (there may be a LiteLLM-level timeout you can pass through `model_kwargs`, but I didn't verify a key name, so I'm not giving you one).
- UNVERIFIED: everything above on your installed version. The keys are verified against `latest` docs and `main` source on Dec 14, 2026; if your install is older, check `info.mini_version` in a trajectory and confirm the keys exist in your version's config before trusting them.
- The one behavior most likely to surprise you is the interactive prompt at the step or cost limit [4]. Test it once with a tiny `step_limit` on a throwaway task so you see exactly what your runner does, rather than finding out mid-batch.

## Sources opened

All accessed Dec 14, 2026.

1. Default agent source on GitHub main, `AgentConfig`, `query()`, `run()`, `serialize()`, `save()`. https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
2. YAML configuration docs, default config example and template variable list. https://mini-swe-agent.com/latest/advanced/yaml_configuration/
3. Local environment source on GitHub main, `LocalEnvironmentConfig` and the timeout handling in `execute()` and `_run()`. https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/environments/local.py
4. InteractiveAgent reference, limit prompt behavior. https://mini-swe-agent.com/v2/reference/agents/interactive/
5. Local models docs, including the embedded LiteLLM model class, `_calculate_cost()`, and the `cost_tracking` guidance. https://mini-swe-agent.com/latest/models/local_models/
