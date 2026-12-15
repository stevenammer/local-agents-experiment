# Config diff table (MUSE QUEUE 7, jobs 1 to 6)

UNTESTED: none of these configs has been run. They parse as YAML (see
Verification below), but that doesn't prove mini-swe-agent accepts
them or that the templates render.

Base: `agent.system_template`, `agent.instance_template`, and
`model.observation_template` are copied verbatim from
`~/workspace/night-queue6/out/MINI_DEFAULT_TEMPLATES.md` (mini.yaml on
main, opened Dec 14, 2026, not pinned to a commit or tag). That file
only contains those three snippets, so it doesn't give the rest of
mini.yaml. No other defaults are invented here, and these files may
not run standalone. That's UNTESTED.

Every diff below is real output from `diff -u mini_F0_baseline.yaml
<arm>`, run in `~/workspace/night-queue7/out/`. It isn't hand written.
Comment header lines that explain an arm show up in the diffs too, and
they're called out separately so the single config change per arm
stays provable.

## Summary

| Config | Single config change vs F0 | Diff hunks | Lines added | Lines removed |
|---|---|---|---|---|
| mini_F0_baseline.yaml | control, see F0 vs defaults below | n/a | n/a | n/a |
| mini_F1_meter.yaml | one meter line appended to model.observation_template | 2 | 10 | 0 |
| mini_F2_thin.yaml | thin system and instance prompt, 201 words total | 1 | 25 | 104 |
| mini_F3_select.yaml | one added sentence on selective reading | 1 | 1 | 0 |
| mini_T4k_truncate.yaml | observation truncation 10000 to 4000 | 3 | 18 | 4 |

Hunk notes, so the counts don't mislead:

- F1 has 2 hunks: one comment header hunk and one config hunk
  (the single meter line). No config line is removed or edited.
- F2 has 1 hunk because the comment header and the prompt sit
  next to each other. The config change is the system and instance
  prompt only; step limit, timeout, wall time, and the observation
  template don't change.
- F3 has 1 hunk and exactly 1 added config line, the one added
  sentence. Its header is identical to F0's header.
- T4k has 3 hunks: one comment header hunk and two observation
  template hunks covering 4 changed lines. Those 4 lines are one
  parameter change (the truncation limit), quoted exactly below.

## F0 vs defaults (job 1)

F0 is the three verbatim templates plus exactly these added lines,
and nothing else:

```yaml
  step_limit: 60
  wall_time_limit_seconds: 1800
environment:
  timeout: 120
```

UNTESTED keys: `agent.step_limit`, `agent.wall_time_limit_seconds`,
and `environment.timeout` do not appear in MINI_DEFAULT_TEMPLATES.md.
Their names and values come from doc29 job 1 only, and their placement
follows the dotted names in doc29 (`step_limit` and
`wall_time_limit_seconds` under `agent:`, `timeout` under
`environment:`). It isn't verified from the templates file that
mini-swe-agent reads these exact key names, and a full diff against
the real mini.yaml can't be shown because the templates file doesn't
contain the full file.

## F1 meter (job 2)

Exact config line added, appended at the end of
`model.observation_template`. Nothing is removed or edited:

```text
    [meter] calls={{ n_model_calls }} elapsed_seconds={{ elapsed_seconds }}
```

Calls and elapsed seconds only; there isn't a token variable.

UNTESTED variables: `n_model_calls` and `elapsed_seconds` do not
appear anywhere in MINI_DEFAULT_TEMPLATES.md. The only variables in
that file are `task`, `system`, `release`, `version`, `machine`,
`output.output`, `output.returncode`, and `output.exception_info`, and
none of those is a call count or an elapsed time. So the meter line
can't be built from verified template variables, and it isn't verified
that these two names are in scope when `observation_template` renders,
or that rendering won't fail or print blanks if they aren't. Don't run
this arm until that's checked against the real mini-swe-agent source.

## F2 thin prompt: what was cut (job 3)

The thin system plus instance prompt is 201 words total by whitespace
split, counting template placeholders and the submit lines. The submit
command text is kept exactly as in the base:

```text
Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>
```

What was cut, compared with F0:

- the Recommended Workflow heading and its numbered step list,
  replaced by one compressed step by step sentence;
- the Command Execution Rules section, including the numbered
  issue / execute / see result / next command loop;
- the repeated reasoning text and tool call requirements, kept once
  in compressed form instead of three times;
- the second, repeated copy of the submit command text (one exact
  copy is kept);
- the example of a correct response;
- the Useful command examples section in full: create a new file,
  edit files with sed (including the Darwin note), view file content,
  and any other command;
- the environment variable prefix example line, kept only as a short
  clause.

Kept: the `{{task}}` placeholder, the system information
placeholders, and the exact submit command text. The system prompt
gains two words ("to fix code") and everything else in the config is
unchanged. UNTESTED: this thin prompt hasn't been run.

## F3 selective reading (job 4)

Exact config line added after workflow step 1 in
`agent.instance_template`. It's one sentence, and nothing else
changes:

```text
    Search first and read only the line ranges you need instead of reading whole files.
```

## T4k truncation (job 5)

Exact template lines changed. Before:

```text
    {%- if output.output | length < 10000 -%}
      "output_head": {{ output.output[:5000] | tojson }},
      "output_tail": {{ output.output[-5000:] | tojson }},
      "elided_chars": {{ output.output | length - 10000 }},
```

After:

```text
    {%- if output.output | length < 4000 -%}
      "output_head": {{ output.output[:2000] | tojson }},
      "output_tail": {{ output.output[-2000:] | tojson }},
      "elided_chars": {{ output.output | length - 4000 }},
```

Head and tail are halved from 5000 to 2000 each so they still add up
to the limit, and `elided_chars` subtracts 4000 instead of 10000.
Nothing else changes. UNTESTED: this truncation hasn't been run.

## Full real diffs vs F0 (job 6)

### mini_F1_meter.yaml vs mini_F0_baseline.yaml

```diff
--- mini_F0_baseline.yaml	2026-12-15 02:38:52.503463433 +0000
+++ mini_F1_meter.yaml	2026-12-15 02:38:52.503905566 +0000
@@ -12,6 +12,15 @@
 # and values come from doc29 job 1 only, and their placement below
 # follows the dotted names in doc29. It isn't verified from the
 # templates file that mini-swe-agent reads these exact key names.
+# F1 change vs F0 (one config change): one meter line appended to
+# model.observation_template, calls and elapsed seconds only, no
+# token variable.
+# UNTESTED variables: n_model_calls and elapsed_seconds do not appear
+# anywhere in MINI_DEFAULT_TEMPLATES.md. They aren't verified template
+# variables, and it isn't verified that they're in scope when
+# observation_template renders, or that rendering won't fail or print
+# blanks if they aren't. Don't run this arm until that's checked
+# against the real mini-swe-agent source.
 agent:
   system_template: |
     You are a helpful assistant that can interact with a computer.
@@ -152,3 +161,4 @@
       {%- if output.exception_info %}, "exception_info": {{ output.exception_info | tojson }}{% endif %}
     }
     {%- endif -%}
+    [meter] calls={{ n_model_calls }} elapsed_seconds={{ elapsed_seconds }}
```

### mini_F2_thin.yaml vs mini_F0_baseline.yaml

```diff
--- mini_F0_baseline.yaml	2026-12-15 02:38:52.503463433 +0000
+++ mini_F2_thin.yaml	2026-12-15 02:38:52.504166668 +0000
@@ -12,124 +12,45 @@
 # and values come from doc29 job 1 only, and their placement below
 # follows the dotted names in doc29. It isn't verified from the
 # templates file that mini-swe-agent reads these exact key names.
+# F2 change vs F0 (one config change): thin system and instance
+# prompt, 201 words total by whitespace split (system plus
+# instance, counting template placeholders and the submit lines).
+# The submit command text is kept exactly as in the base.
+# What was cut, compared with F0:
+# - the Recommended Workflow heading and its numbered step list,
+#   replaced by one compressed step by step sentence;
+# - the Command Execution Rules section, including the numbered
+#   issue / execute / see result / next command loop;
+# - the repeated reasoning text and tool call requirements, kept
+#   once in compressed form instead of three times;
+# - the second, repeated copy of the submit command text (one exact
+#   copy is kept);
+# - the example of a correct response;
+# - the Useful command examples section in full: create a new file,
+#   edit files with sed (including the Darwin note), view file
+#   content, and any other command;
+# - the environment variable prefix example line, kept only as a
+#   short clause.
+# Kept: the task placeholder, the system information placeholders,
+# and the exact submit command text.
+# UNTESTED: this thin prompt hasn't been run.
 agent:
   system_template: |
-    You are a helpful assistant that can interact with a computer.
+    You are a helpful assistant that can interact with a computer to fix code.
   instance_template: |
     Please solve this issue: {{task}}
 
-    You can execute bash commands and edit files to implement the necessary changes.
+    You can execute bash commands and edit files to implement the necessary changes. Work step by step: find and read the relevant files, create a script that reproduces the issue, edit the source code, rerun your script to verify the fix, and test edge cases. Each response must include reasoning text and at least one bash tool call. Commands run in a new subshell each time, so directory and environment changes don't persist; prefix a command with a cd or variable assignment when you need them. If a command fails, read the error, change your approach, and try again instead of repeating the same command. Keep your edits small and focused on the issue, and don't change unrelated code. Before submitting, check that you haven't left test files, debug output, or unrelated changes in the repository. When your fix is verified, finish as follows.
 
-    ## Recommended Workflow
-
-    This workflow should be done step-by-step so that you can iterate on your changes and any possible problems.
-
-    1. Analyze the codebase by finding and reading relevant files
-
-    2. Create a script to reproduce the issue
-
-    3. Edit the source code to resolve the issue
-
-    4. Verify your fix works by running your script again
-
-    5. Test edge cases to ensure your fix is robust
-
-    6. Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
-
-       Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>
-
-    ## Command Execution Rules
-
-    You are operating in an environment where
-
-    1. You issue at least one command
-
-    2. The system executes the command(s) in a subshell
-
-    3. You see the result(s)
-
-    4. You write your next command(s)
-
-    Each response should include:
-
-    1. **Reasoning text** where you explain your analysis and plan
-
-    2. At least one tool call with your command
-
-    **CRITICAL REQUIREMENTS:**
-
-    - Your response SHOULD include reasoning text explaining what you're doing
-
-    - Your response MUST include AT LEAST ONE bash tool call
-
-    - Directory or environment variable changes are not persistent. Every action is executed in a new subshell.
-
-    - However, you can prefix any action with `MY_ENV_VAR=MY_VALUE cd /path/to/working/dir && ...` or write/load environment variables from files
-
-    - Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
+    Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
 
     Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>
 
-    Example of a CORRECT response: <example_response>
-
-    I need to understand the structure of the repository first. Let me check what files are in the current directory to get a better understanding of the codebase.
-
-    [Makes bash tool call with {"command": "ls -la"} as arguments]
-
-    </example_response>
-
     <system_information>
 
     {{system}} {{release}} {{version}} {{machine}}
 
     </system_information>
-
-    ## Useful command examples
-
-    ### Create a new file:
-
-    ```bash
-    cat <<'EOF' > newfile.py
-    import numpy as np
-    hello = "world"
-    print(hello)
-    EOF
-    ```
-
-    ### Edit files with sed:
-
-    {%- if system == "Darwin" -%}
-    <important>
-    You are on MacOS. For all the below examples, you need to use `sed -i ''` instead of `sed -i`.
-    </important>
-    {%- endif -%}
-
-    ```bash
-    # Replace all occurrences
-    sed -i 's/old_string/new_string/g' filename.py
-
-    # Replace only first occurrence
-    sed -i 's/old_string/new_string/' filename.py
-
-    # Replace first occurrence on line 1
-    sed -i '1s/old_string/new_string/' filename.py
-
-    # Replace all occurrences in lines 1-10
-    sed -i '1,10s/old_string/new_string/g' filename.py
-    ```
-
-    ### View file content:
-
-    ```bash
-    # View specific lines with numbers
-    nl -ba filename.py | sed -n '10,20p'
-    ```
-
-    ### Any other command you want to run
-
-    ```bash
-    anything
-    ```
   step_limit: 60
   wall_time_limit_seconds: 1800
 environment:
```

### mini_F3_select.yaml vs mini_F0_baseline.yaml

```diff
--- mini_F0_baseline.yaml	2026-12-15 02:38:52.503463433 +0000
+++ mini_F3_select.yaml	2026-12-15 02:38:52.504608671 +0000
@@ -25,6 +25,7 @@
     This workflow should be done step-by-step so that you can iterate on your changes and any possible problems.
 
     1. Analyze the codebase by finding and reading relevant files
+    Search first and read only the line ranges you need instead of reading whole files.
 
     2. Create a script to reproduce the issue
 
```

### mini_T4k_truncate.yaml vs mini_F0_baseline.yaml

```diff
--- mini_F0_baseline.yaml	2026-12-15 02:38:52.503463433 +0000
+++ mini_T4k_truncate.yaml	2026-12-15 02:38:52.504903623 +0000
@@ -12,6 +12,20 @@
 # and values come from doc29 job 1 only, and their placement below
 # follows the dotted names in doc29. It isn't verified from the
 # templates file that mini-swe-agent reads these exact key names.
+# T4k change vs F0 (one config change): observation truncation
+# lowered from 10000 to 4000 characters. Head and tail are halved
+# from 5000 to 2000 each so they still add up to the limit, and
+# elided_chars subtracts 4000 instead of 10000. Exact template
+# lines changed (before, then after):
+#   before: {%- if output.output | length < 10000 -%}
+#   after:  {%- if output.output | length < 4000 -%}
+#   before: "output_head": {{ output.output[:5000] | tojson }},
+#   after:  "output_head": {{ output.output[:2000] | tojson }},
+#   before: "output_tail": {{ output.output[-5000:] | tojson }},
+#   after:  "output_tail": {{ output.output[-2000:] | tojson }},
+#   before: "elided_chars": {{ output.output | length - 10000 }},
+#   after:  "elided_chars": {{ output.output | length - 4000 }},
+# UNTESTED: this truncation hasn't been run.
 agent:
   system_template: |
     You are a helpful assistant that can interact with a computer.
@@ -136,7 +150,7 @@
   timeout: 120
 model:
   observation_template: |
-    {%- if output.output | length < 10000 -%}
+    {%- if output.output | length < 4000 -%}
     {
       "returncode": {{ output.returncode }},
       "output": {{ output.output | tojson }}
@@ -145,9 +159,9 @@
     {%- else -%}
     {
       "returncode": {{ output.returncode }},
-      "output_head": {{ output.output[:5000] | tojson }},
-      "output_tail": {{ output.output[-5000:] | tojson }},
-      "elided_chars": {{ output.output | length - 10000 }},
+      "output_head": {{ output.output[:2000] | tojson }},
+      "output_tail": {{ output.output[-2000:] | tojson }},
+      "elided_chars": {{ output.output | length - 4000 }},
       "warning": "Output too long."
       {%- if output.exception_info %}, "exception_info": {{ output.exception_info | tojson }}{% endif %}
     }
```

## Verification

- `diff -u mini_F0_baseline.yaml <arm>` was run for each arm in
  `~/workspace/night-queue7/out/`; hunk, added line, and removed line
  counts in the summary table come from that output, and the full
  output is pasted above.
- YAML parse: all five configs parse cleanly with PyYAML 6.0.1
  (`yaml.safe_load`). Each one has top level keys `agent`,
  `environment`, and `model`; `agent` has `system_template`,
  `instance_template`, `step_limit`, and `wall_time_limit_seconds`;
  `environment` is `timeout: 120`; `model` has
  `observation_template`.
- Parse success doesn't verify that mini-swe-agent reads the
  UNTESTED keys, that the F1 meter variables exist, or that any arm
  runs. All of that stays UNTESTED until it's checked against the
  real source or run.

## Verification with config_diff.py (queue 7 job 7, run Dec 14, 2026)

Ran `python3 config_diff.py mini_F0_baseline.yaml <arm>` for each arm.
Every arm exits 0 at the default limit of 1 differing top-level key:

- mini_F1_meter.yaml: Differing top-level keys (1): model
- mini_F2_thin.yaml: Differing top-level keys (1): agent
- mini_F3_select.yaml: Differing top-level keys (1): agent
- mini_T4k_truncate.yaml: Differing top-level keys (1): model

So each arm is provably a single top-level-key change from F0. That doesn't
prove the configs run against mini-swe-agent; nothing here has been run
against it, and the UNTESTED flags in the config headers still stand.
