# Format error and no tool call (MUSE QUEUE 9, job 2)

Verdict: a prose reply with no tool call doesn't end the run by
itself. It raises `FormatError`, the agent appends a user message
telling the model every response must include a tool call, and the
loop asks again. Only after a run of consecutive format errors, 3 by
default, does the run end, with exit status `RepeatedFormatError`.
Separately, the string "action was not executed" isn't the no tool
call path at all. It's padding for actions that never got an output,
for example the submit command in the interactive agent. Reading that
string as "the model wrote prose and the run died" would be a
misdiagnosis, so it's worth checking which of the two a trajectory
actually shows.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/utils/actions_toolcall.py
- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/models/litellm_model.py
- OPENED Dec 14, 2026:
  https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/exceptions.py
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/v2/reference/agents/interactive/
  It reproduces the interactive agent class.
- NOT OPENED: the text based action parser. The prose with no fenced
  command case in text mode isn't verified here.
- All GitHub files were read on `main` with no commit hash visible, so
  nothing here is version pinned.

## What happens on a prose reply, step by step

The litellm model class collects tool calls, defaulting to an empty
list, and hands them to the parser. Quoted as opened:

```python
    def _parse_actions(self, response) -> list[dict]:
        """Parse tool calls from the response. Raises FormatError if unknown tool."""
        tool_calls = response.choices[0].message.tool_calls or []
        return parse_toolcall_actions(
            tool_calls,
            format_error_template=self.config.format_error_template,
            template_kwargs={"finish_reason": response.choices[0].finish_reason},
        )
```

The parser raises on an empty list. Quoted as opened:

```python
    if not tool_calls:
        raise FormatError(
            {
                "role": "user",
                "content": Template(format_error_template, undefined=StrictUndefined).render(
                    error="No tool calls found in the response. Every response MUST include at least one tool call.",
                    actions=[],
                    has_tool_calls=False,
                    **template_kwargs,
                ),
                "extra": {"interrupt_type": "FormatError"},
            }
        )
```

So the model gets its own `format_error_template` rendered with that
error text, plus `has_tool_calls=False` and the `finish_reason`, which
lets a template tell a plain prose reply apart from a reply cut off at
the output limit. The exception type itself is a flow interrupt, not a
crash. Quoted as opened from `exceptions.py`:

```python
class FormatError(InterruptAgentFlow):
    """Raised when the LM's output is not in the expected format."""
```

The agent loop catches it, counts it, and either retries or exits.
Quoted as opened from `default.py`:

```python
            except FormatError as e:
                # The call was billed before parsing failed, so query() never got to charge it.
                self.cost += e.messages[0].get("extra", {}).get("cost", 0.0)
                self.n_consecutive_format_errors += 1
                if 0 < self.config.max_consecutive_format_errors <= self.n_consecutive_format_errors:
                    self.add_messages(
                        *e.messages,
                        {
                            "role": "exit",
                            "content": "RepeatedFormatError",
                            "extra": {"exit_status": "RepeatedFormatError", "submission": ""},
                        },
                    )
                else:
                    self.add_messages(*e.messages)
```

And the limit's default, quoted as opened:

```python
    max_consecutive_format_errors: int = 3
    """Exit after this many format errors in a row (0 = no limit)."""
```

A clean step resets the counter, quoted as opened:

```python
                self.step()
                self.n_consecutive_format_errors = 0 # reset on any clean step
```

## Is there a retry?

Yes, but it's the agent loop asking again, not a resend of the same
request. Each format error appends the error message to the history
and the next step makes a fresh model call with that longer history.
So a single prose summary costs one extra call and the run continues.
Three prose replies in a row, with the default config, end it with
`exit_status` set to `RepeatedFormatError` and an empty submission.
Setting `max_consecutive_format_errors` to 0 removes the cap, per the
docstring quoted above, and then prose replies could loop until some
other limit trips. Whether any given config changes that value is a
config question, UNVERIFIED here.

One cost detail: the failed call still counts. The agent adds the
cost carried on the error message, and `n_calls` was already
incremented before the model call, so format errors burn step budget
too. That's read from the quoted code, UNTESTED on a live run.

## Where "action was not executed" actually comes from

It's the padding dict in the observation formatter, quoted as opened:

```python
    not_executed = {"output": "", "returncode": -1, "exception_info": "action was not executed"}
    padded_outputs = outputs + [not_executed] * (len(actions) - len(outputs))
```

That only runs when there are actions but fewer outputs than actions.
A prose reply has no actions, so it never reaches this code. The
usual way to get fewer outputs is the submit command: the environment
raises `Submitted` instead of returning an output. In the interactive
agent, the observation formatting sits in a `finally` block, quoted as
opened:

```python
        except Submitted as e:
            self._check_for_new_task_or_submit(e)
        finally:
            result = self.add_messages(
                *self.model.format_observation_messages(message, outputs, self.get_template_vars())
            )
```

So in interactive mode the submit action itself gets padded with
returncode -1 and "action was not executed", even though the run
succeeded. In the default agent, `execute_actions` builds the outputs
list in one comprehension with no `finally`, so a `Submitted` raise
skips observation formatting entirely and no padding message appears.
Which agent class a given batch used decides which behavior shows up
in its trajectories, and that wasn't checked here.

## How to tell the two apart in a trajectory

- Prose, no tool call: a user message rendered from
  `format_error_template` with the "No tool calls found" error, and
  `interrupt_type` set to `FormatError`. If it ends the run, the exit
  status is `RepeatedFormatError`.
- Padding: a tool message with returncode -1 and `exception_info` set
  to "action was not executed", following an action that was issued
  but produced no output, most often the submit command.
