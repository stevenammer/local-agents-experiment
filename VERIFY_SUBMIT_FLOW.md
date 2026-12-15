# Verify submit flow (MUSE QUEUE 10, job 5)

Verdict: the model decides. There's no test run, no diff check, and
no confirmation step in the core loop. A run submits when a command's
output starts with the sentinel line and the command exits 0. Whatever
text follows the sentinel becomes the submission. `Submitted` in
`exit_status` means exactly that happened, and nothing more. It
doesn't mean a patch exists, it doesn't mean the patch is correct,
and it doesn't even mean the submission text is non-empty.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/environments/local.py
- OPENED Dec 14, 2026:
  https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/advanced/yaml_configuration/
  This reproduces config examples, including a SWE-bench style config
  with patch submission instructions.
- NOT OPENED: the docker environment and the batch runner that
  produced the real patch files. So whether the batch's patch came
  from the submission text or from a `git diff` run by the harness
  after the agent stopped is UNVERIFIED here. Both paths exist, and
  they aren't the same thing.
- All GitHub files were read on `main` with no commit hash visible,
  so nothing here is version pinned.

## How the submit is decided

The environment checks every command's output. Quoted as opened,
trimmed:

```python
        lines = output.get("output", "").lstrip().splitlines(keepends=True)
        if lines and lines[0].strip() == "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" and output["returncode"] == 0:
            submission = "".join(lines[1:])
```

Three consequences fall out of those lines:

- The sentinel has to be the first line of output, after leading
  whitespace is stripped. A command that prints anything before it
  doesn't submit.
- The command has to exit 0. A failing submit command doesn't submit,
  and the model sees the error output and can retry.
- Everything after the first line is the submission, verbatim. If the
  model runs the sentinel alone, the submission is an empty string
  and the run still counts as submitted.

The environment then raises `Submitted` carrying an exit message,
quoted as opened, trimmed:

```python
                    "extra": {"exit_status": "Submitted", "submission": submission},
```

The agent loop catches that interrupt, appends the exit message, and
breaks. The trajectory's `info.exit_status` and `info.submission` are
copied from that last message's `extra`, so the saved record is only
as meaningful as the sentinel event itself.

## Where the git diff comes in

The core code doesn't run `git diff`. The diff is a config level
instruction to the model. The opened YAML guide's SWE-bench style
config tells the model to create a patch file first, then submit by
printing the sentinel and the patch together. Quoted as opened,
trimmed:

> Run `git diff -- path/to/file1 path/to/file2 > patch.txt`

So in that config, the patch reaches the submission only because the
model cat's the patch file after the sentinel in the same command.
If the model submits the sentinel alone, forgets the cat, or cat's
the wrong file, `exit_status` still says `Submitted` and the
submission is empty or wrong, even if the working tree has a real fix
in it.

The default config in the same guide is different. It just tells the
model to echo the sentinel, with no patch step at all. In that setup
the submission text carries nothing, and any patch has to come from
the harness diffing the working tree after the run. Which of these
the batch used is UNVERIFIED here, and it's worth pinning down,
because it changes what an empty submission means:

- Patch in submission: empty submission with `Submitted` means the
  model submitted badly, and the fix may still be sitting in the
  tree, unscored.
- Patch from harness diff: empty submission is expected, and only
  the patch file matters.

## What "Submitted" actually means

It means the model chose to stop by emitting the sentinel in a
successful command. It doesn't mean:

- the task is solved, since nothing in the loop runs tests;
- a patch was produced, since the submission can be empty;
- the patch matches the working tree, since the model controls what
  text follows the sentinel;
- the model did any work at all, since it can submit on step one.

For scoring, treat `Submitted` as a stop reason, not a result. The
result is the patch bytes and the hidden tests. A `Submitted` run
with an empty patch and a `RepeatedFormatError` run with a real patch
are both possible, and doc 33's real data already shows the second
one happens. Any taxonomy that ranks `Submitted` above other exit
statuses without looking at the patch is reading the label, not the
run.
