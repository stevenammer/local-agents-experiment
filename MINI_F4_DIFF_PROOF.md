# Mini F4 diff proof (job 5)

UNTESTED: `mini_F4_must_edit.yaml` hasn't been run. This file only proves
how it differs from `mini_F0_baseline.yaml`; it doesn't show that the
added instruction works, and nothing here enforces it in code.

## The one change

F4 is F0 plus exactly one added instruction block in
`agent.instance_template`, placed after workflow step 6. The header
comments were also updated to describe F4 accurately; comment-only lines
show in the diff but don't count toward the top-level key limit, per
`config_diff.py --help`, which was read before this run.

Added instruction lines, quoted exactly as they appear in the YAML
(without the four-space template indent):

```text
## Required change before submitting

You must change at least one non-test file to solve this task, and you must show the output of `git diff --stat` before you submit. If that output is empty, or if it lists only test files, you haven't finished yet, so don't submit.

If the visible tests already pass, don't conclude that the code is already correct. The task text still describes behavior that's missing, so find that behavior and implement it, then check `git diff --stat` again before submitting.
```

Added header comment lines, quoted exactly:

```text
# F4 change vs F0 (one config change): one added instruction block in
# agent.instance_template, placed after workflow step 6. It says the
# agent must change at least one non-test file, must show
# `git diff --stat` before submitting, and must still implement the
# behavior the task text describes even if the visible tests already
# pass. Nothing else in the config values changes.
# UNTESTED: this added instruction hasn't been run, and it isn't
# verified that it'll stop an empty-patch submit. It's a prompt
# instruction only; nothing here enforces it in code.
```

## Proof run

Command actually run:

```text
python3 /home/hatch/workspace/night-queue7/out/config_diff.py /home/hatch/workspace/night-queue7/out/mini_F0_baseline.yaml /home/hatch/workspace/night-queue9/out/mini_F4_must_edit.yaml
```

Output actually produced (exit code 0):

```text
--- /home/hatch/workspace/night-queue7/out/mini_F0_baseline.yaml
+++ /home/hatch/workspace/night-queue9/out/mini_F4_must_edit.yaml
@@ -12,6 +12,15 @@
 # and values come from doc29 job 1 only, and their placement below
 # follows the dotted names in doc29. It isn't verified from the
 # templates file that mini-swe-agent reads these exact key names.
+# F4 change vs F0 (one config change): one added instruction block in
+# agent.instance_template, placed after workflow step 6. It says the
+# agent must change at least one non-test file, must show
+# `git diff --stat` before submitting, and must still implement the
+# behavior the task text describes even if the visible tests already
+# pass. Nothing else in the config values changes.
+# UNTESTED: this added instruction hasn't been run, and it isn't
+# verified that it'll stop an empty-patch submit. It's a prompt
+# instruction only; nothing here enforces it in code.
 agent:
   system_template: |
     You are a helpful assistant that can interact with a computer.
@@ -37,6 +46,12 @@
     6. Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.
 
        Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>
+
+    ## Required change before submitting
+
+    You must change at least one non-test file to solve this task, and you must show the output of `git diff --stat` before you submit. If that output is empty, or if it lists only test files, you haven't finished yet, so don't submit.
+
+    If the visible tests already pass, don't conclude that the code is already correct. The task text still describes behavior that's missing, so find that behavior and implement it, then check `git diff --stat` again before submitting.
 
     ## Command Execution Rules
 
Differing top-level keys (1): agent
OK: 1 differing top-level key(s), limit is 1.
```

Reading of that output: exactly one top-level key differs, `agent`,
which is the key that holds `instance_template`. `environment` and
`model` don't differ. The tool printed OK against its default limit of
1 differing top-level key and exited 0.

## Honesty notes carried over from F0

The F0 header warnings still apply unchanged and weren't weakened: the
base templates come from a file that doesn't contain the rest of the
upstream config, so this file may not run standalone, and the
`agent.step_limit`, `agent.wall_time_limit_seconds`, and
`environment.timeout` key names aren't verified from that templates
file. UNVERIFIED on both points.
