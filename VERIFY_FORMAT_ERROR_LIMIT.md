# Verify format error limit (MUSE QUEUE 10, job 3)

Verdict: it's an `AgentConfig` field in mini-swe-agent's default
agent, it defaults to 3, and a config overrides it under the `agent:`
section. Raising it can help a small model that sometimes recovers
after a format nudge, but it isn't free, because every failed reply
still costs a model call and grows the history. My judgment call for
job 8 is below, and it isn't a measured result.

RECOMMENDED VALUE: 5

That's `max_consecutive_format_errors: 5` for the F6 config in job 8.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
  Read on `main`, no commit hash visible, so it isn't version pinned.
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/advanced/yaml_configuration/
- NOT OPENED: the config loader that merges YAML files and command
  line overrides, and the F0 baseline config itself. So the exact
  merge order for a given batch is UNVERIFIED here, and whether F0
  already sets this key is UNVERIFIED here. Job 8 has to check F0
  before it claims a one change diff.

## Where it's set, and the default

It's declared on `AgentConfig`, quoted as opened, trimmed:

```python
    max_consecutive_format_errors: int = 3
    """Exit after this many format errors in a row (0 = no limit)."""
```

The agent builds its config from keyword arguments, quoted as opened:

```python
        self.config = config_class(**kwargs)
```

And the loop enforces it, quoted as opened, trimmed:

```python
                self.n_consecutive_format_errors += 1
                if 0 < self.config.max_consecutive_format_errors <= self.n_consecutive_format_errors:
```

Two details in that condition matter. First, 0 means no limit, so
don't use 0 as a forgiving value. Second, it's consecutive errors,
and a clean step resets the counter, so the limit only kills a run
that's stuck in a row, not a run that slips now and then.

## How a config overrides it

The YAML guide puts agent settings like `step_limit` and `cost_limit`
under the top level `agent:` key, and it describes that section as
agent configuration. This field is an `AgentConfig` field, same as
those two, so the override is:

```yaml
agent:
  max_consecutive_format_errors: 5
```

That's read from the opened docs and source together. The loader
itself wasn't opened, so if a batch passes config some other way, the
placement is UNVERIFIED until someone checks that path. A quick sanity
check exists either way: the trajectory serializes the agent config,
so a finished run shows the value that was actually in force.

## Would raising it from 3 help a small model?

It can, and the real data says the failure is live. Doc 33 reports
real trajectories ending in `RepeatedFormatError`, and one of those
runs still left a non-empty patch. That means the model had done real
work and then died on format, so extra chances could have converted
that run into a submit. That's the case for raising it.

The case against going far is just as concrete:

- Every format error is a full model call. It burns step budget, wall
  time, and Kaggle minutes, and it appends the bad reply plus the
  error message to a history that doesn't shrink. In a setup that's
  already hitting context overflow, extra retries push the window
  closer to full.
- If the model isn't recovering, a higher limit doesn't fix anything.
  It just makes a dead run die later and cost more.
- One common cause won't be fixed by retries at all. The opened
  config's format error template has a special case for a reply cut
  off at the output limit before any tool call appeared. If that's
  the cause, the fix is shorter replies or a bigger output budget,
  not more attempts at the same length. Which cause dominates in the
  real trajectories is UNVERIFIED here.

## Why 5, and not 4, 10, or 0

This is judgment, not measurement, and it's labeled that way on
purpose.

- 5 gives two extra chances per stuck episode. That's enough to test
  whether recovery happens at all, which is the question F6 is asking.
- It's still a small, bounded cost. A run that never recovers wastes
  at most two extra calls per episode compared with the baseline,
  so the arm stays comparable on minutes.
- 4 is only one extra chance. If the model needs a nudge and then a
  second try to land a clean call, 4 can miss the effect and F6 reads
  as a null for the wrong reason.
- 10 or 0 lets a stuck model loop, fills the window faster, and
  muddies the comparison, because run length and overflow rate would
  move along with the format change.

What would refute 5: F6 runs where format errors still end runs, but
the extra calls show the model repeating the same prose instead of
recovering. Then the limit isn't the binding problem, and the next
lever is the format error template or the output budget, not a bigger
number. What would support it: runs that pass 3 consecutive errors,
recover, and submit, with no big jump in minutes or overflow.
