# Mini default templates

Date accessed: Dec 14, 2026.

## Source status

- OPENED: https://github.com/swe-agent/mini-swe-agent/blob/main/src/minisweagent/config/mini.yaml
- File path: `src/minisweagent/config/mini.yaml`
- Branch: `main`. I didn't see a tag or commit hash on the page I opened, so I'm not supplying one.
- OPENED: https://mini-swe-agent.com/latest/usage/mini/ . It says the `mini` command uses `mini.yaml` when you don't pass a config, and its run script sets the default config file to `mini.yaml` unless `MSWEA_MINI_CONFIG_PATH` overrides it. That's why this file copies `mini.yaml`, not `default.yaml`.
- OPENED for the naming check only: https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/default.yaml . It isn't the same file. Its system template is longer, its instance template drops the Recommended Workflow heading and the command execution rules section, and its observation template uses returncode and output tags instead of JSON. Don't swap these in by mistake.
- The three blocks below are the YAML snippets as they sit in `mini.yaml`. I haven't paraphrased, trimmed, or reworded them. Indentation follows the YAML block scalars in the opened file and the matching default config reproduced on the docs page.

## agent.system_template

````yaml
agent:
  system_template: |
    You are a helpful assistant that can interact with a computer.
````

## agent.instance_template

````yaml
agent:
  instance_template: |
    Please solve this issue: {{task}}

    You can execute bash commands and edit files to implement the necessary changes.

    ## Recommended Workflow

    This workflow should be done step-by-step so that you can iterate on your changes and any possible problems.

    1. Analyze the codebase by finding and reading relevant files

    2. Create a script to reproduce the issue

    3. Edit the source code to resolve the issue

    4. Verify your fix works by running your script again

    5. Test edge cases to ensure your fix is robust

    6. Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.

       Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>

    ## Command Execution Rules

    You are operating in an environment where

    1. You issue at least one command

    2. The system executes the command(s) in a subshell

    3. You see the result(s)

    4. You write your next command(s)

    Each response should include:

    1. **Reasoning text** where you explain your analysis and plan

    2. At least one tool call with your command

    **CRITICAL REQUIREMENTS:**

    - Your response SHOULD include reasoning text explaining what you're doing

    - Your response MUST include AT LEAST ONE bash tool call

    - Directory or environment variable changes are not persistent. Every action is executed in a new subshell.

    - However, you can prefix any action with `MY_ENV_VAR=MY_VALUE cd /path/to/working/dir && ...` or write/load environment variables from files

    - Submit your changes and finish your work by issuing the following command: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`.

    Do not combine it with any other command. <important>After this command, you cannot continue working on this task.</important>

    Example of a CORRECT response: <example_response>

    I need to understand the structure of the repository first. Let me check what files are in the current directory to get a better understanding of the codebase.

    [Makes bash tool call with {"command": "ls -la"} as arguments]

    </example_response>

    <system_information>

    {{system}} {{release}} {{version}} {{machine}}

    </system_information>

    ## Useful command examples

    ### Create a new file:

    ```bash
    cat <<'EOF' > newfile.py
    import numpy as np
    hello = "world"
    print(hello)
    EOF
    ```

    ### Edit files with sed:

    {%- if system == "Darwin" -%}
    <important>
    You are on MacOS. For all the below examples, you need to use `sed -i ''` instead of `sed -i`.
    </important>
    {%- endif -%}

    ```bash
    # Replace all occurrences
    sed -i 's/old_string/new_string/g' filename.py

    # Replace only first occurrence
    sed -i 's/old_string/new_string/' filename.py

    # Replace first occurrence on line 1
    sed -i '1s/old_string/new_string/' filename.py

    # Replace all occurrences in lines 1-10
    sed -i '1,10s/old_string/new_string/g' filename.py
    ```

    ### View file content:

    ```bash
    # View specific lines with numbers
    nl -ba filename.py | sed -n '10,20p'
    ```

    ### Any other command you want to run

    ```bash
    anything
    ```
````

## model.observation_template

````yaml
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
    {%- endif -%}
````

## Flags

- This is `main` as opened on Dec 14, 2026. It isn't pinned to a release, so a later commit could change it. If FREEHAND_F1_CONFIG.yaml needs a frozen reference, pin the commit you actually run.
- The observation template sits under `model:`, not under `agent:`. The other two sit under `agent:`.
