# Fake trajectory fixtures

Three small fake mini-swe-agent trajectories that every trajectory
tool's tests can share, so each test file doesn't invent its own
shape. They aren't real captures, and nothing in them is measured.
The tasks, commands, outputs, patches, and token counts are all
invented, and each file says so in its `_fixture` key.

## The three cases

| File | Case | What it shows | Usage total |
|---|---|---|---|
| `fixture-clean-pass.json` | Clean pass | Reads a file, fixes it, verifies, submits with `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`. `info.submission` holds a non-empty patch. | 4,740 tokens over 3 assistant steps |
| `fixture-context-overflow.json` | Context overflow | Two huge observations in the truncated `output_head` and `output_tail` form, then the run stops with no submission. `info.error` carries modeled context-length wording. | 122,750 tokens over 2 assistant steps |
| `fixture-git-commit-empty-diff.json` | Git commit, then empty diff | The agent commits its fix, `git diff` and `git status --short` come back empty, and it submits anyway. `info.submission` is empty, so a patch captured from the diff has nothing in it. | 4,080 tokens over 3 assistant steps |

Each file's `info.instance_id` matches its file name without
`.json`, so tools that key tasks by either one agree on these.

## Shape

The shape's modeled on MINI_DEFAULT_TEMPLATES.md and on the
trajectory tool docs in this workspace. It isn't verified against
a real trajectory file, so treat every field below as UNTESTED
until somebody opens a real one and checks.

What's modeled, and where it came from:

- Top level is a JSON object with `trajectory_format`
  (`mini-swe-agent-1.1`), an `info` object, and a `messages` list.
  That wrapping follows traj_diff.py's docstring, which flags it
  as unverified. traj_tokens.py also accepts a bare message list
  or a list under `trajectory` or `history`.
- `info.instance_id` names the task and `info.submission` holds
  the final patch, following traj_diff.py's documented key search.
  `info.exit_status` and `info.error` are modeled values with no
  confirmed real counterpart, and the overflow file's error
  wording isn't a provider quote. Where a real run records a
  context-length error is UNTESTED.
- The system message is the mini.yaml system template verbatim
  from MINI_DEFAULT_TEMPLATES.md: "You are a helpful assistant
  that can interact with a computer."
- The first user message is an abbreviated modeled instance
  prompt, not the full template. It keeps the submit command
  exactly as the template gives it:
  `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
- Assistant messages carry reasoning text in `content`, the
  command in `extra.actions` as a list of `{"command": ...}`
  objects, and token usage at `extra.response.usage` with
  `prompt_tokens`, `completion_tokens`, and `total_tokens`. The
  actions shape follows traj_diff.py and the usage shape follows
  traj_tokens.py. Both tools flag their shapes as unverified.
- Observation user messages are JSON strings in the mini.yaml
  observation template's shape: `returncode` and `output` for
  short output, and `output_head`, `output_tail`, `elided_chars`,
  and `warning` ("Output too long.") for long output.
- The `_fixture` key at the top of each file marks it as modeled.
  Real files won't have it, and no tool should rely on it. It's
  there so a fixture can't be mistaken for a capture.

## Using them

Point a tool at the files directly, or copy them into a temp
directory in a test and rename them when a test needs a specific
task id. Every assistant step in all three files carries usage,
so token tools have something to sum. A test that needs missing
or partial usage should strip `extra.response.usage` from a copy
rather than editing these files, so the shared cases stay stable.

If a real trajectory turns up and its shape differs, fix these
fixtures to match it and say what changed here. Until then,
they're a shared guess, labeled as one.
