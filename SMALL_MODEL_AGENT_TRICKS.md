# Small model agent tricks

Job 22, MUSE QUEUE 10. This note covers techniques that reportedly help
small open models in agent loops. It doesn't treat every trick as proven.
Each entry says whether the source measured it, whether the tasks were
coding tasks, and whether I actually opened the source.

## The failures we're mapping to

From doc33, the observed real failures are:

- Overflow: runs ending in `ContextWindowExceededError`, with an empty
  patch in one case and a non-empty patch in another.
- Format failure: runs ending in `RepeatedFormatError`, described in
  doc33 as the no-tool-call path after 3 consecutive format errors. One
  such run still left a non-empty patch.
- Results so far are v2 1/6, v3 1/6, and v4 3/6 hidden-test passes.
  Doc33 says v4 also shortened tool output from 10000 to 4000 chars and
  used a prebuilt llama.cpp binary. That's a confounded signal, not
  proof that truncation caused the jump. I won't claim otherwise here.
  A control run with shortened output off was still running in doc33.

Anything below that I call a fit for overflow or format failure is a
mapping from the mechanism, not a measured result on our runs. That
mapping is UNVERIFIED until it's tested on our setup.

## Measured on coding tasks

### 1. Bound what one observation can dump into context

- Source: SWE-agent paper, arXiv HTML. OPENED:
  https://arxiv.org/html/2405.15793
- What it changed: the file viewer shows at most 100 lines at a time,
  search commands return at most 50 results, and a search over that cap
  returns no results and asks for a more specific query instead.
- Measured on coding tasks: yes. SWE-bench Lite, GPT-4 Turbo, 300
  instances. The paper's Table 3 reports 18.0% resolved with the
  100-line viewer, 14.3% with a 30-line viewer, and 12.7% with a
  full-file viewer. Summarized search reports 18.0%, no search 15.7%,
  and iterative search 12.0%.
- Caveat: this isn't a small open model, and it isn't a direct test of
  truncating bash output at 4000 chars. It shows bounded, summarized
  observations beat dumping everything in that setup. It doesn't prove
  our 4000-char cap is the right number, or that the cap caused v4's
  3/6. UNVERIFIED for our model and loop.
- Fit: overflow, directly. It caps how fast history grows per step.

### 2. Collapse old observations instead of keeping full history

- Source: SWE-agent paper, arXiv HTML. OPENED:
  https://arxiv.org/html/2405.15793
- What it changed: observations before the last 5 are each collapsed to
  a single line, keeping the plan and action history while dropping
  most old output. The paper says this allows more interaction cycles
  and avoids showing outdated file information.
- Measured on coding tasks: yes, same SWE-bench Lite ablation. Last 5
  observations reports 18.0% resolved and full history reports 15.0%.
- Caveat: again GPT-4 Turbo, not a small model. Also, this changes the
  history the model sees, so it isn't the same design as a linear
  append-only history. Whether it's compatible with how we want to
  read trajectories is a design question, not settled by the paper.
- Fit: overflow, directly. It's the other half of truncation: cap each
  new observation, and shrink the old ones.

### 3. Give one worked demonstration of the loop

- Source: SWE-agent paper, arXiv HTML. OPENED:
  https://arxiv.org/html/2405.15793
- What it changed: agents get instructions, documentation, and a
  demonstration of correct use. The ablation removes the demonstration.
- Measured on coding tasks: yes, same ablation. With the demonstration
  it's 18.0% on SWE-bench Lite and without it it's 16.3%. The shell-only
  baseline in Table 1 reports 11.00% with a demonstration and 7.33%
  without one.
- Caveat: one demonstration in that prompt, with a large model. It
  doesn't tell us how many examples a small model needs, or whether a
  short tool-call example beats a full trajectory example. A full
  trajectory also costs context on every run, which cuts against the
  overflow problem.
- Fit: format failure first, because the model sees the exact shape of
  a valid turn. Overflow second, and it can hurt there if the example
  is long.

### 4. Use the simplest edit format the model can actually emit

- Source: Aider code editing benchmarks. OPENED:
  https://aider.chat/docs/benchmarks.html
- What it changed: four edit formats were compared on 133 Exercism
  Python exercises. The `whole` format asks for the updated file in a
  normal markdown fenced block. The `diff` format asks for original and
  updated blocks. The two function-call formats ask for the same edits
  inside the functions API structure.
- Measured on coding tasks: yes. Aider reports plain text formats
  worked best, `whole` was the most reliable across the GPT-3.5 and
  GPT-4 models tested, and function calls performed worse for all
  models tested. For one GPT-3.5 comparison it reports `whole` at 46%
  for the February model and 39% for the June models, with `diff`
  dropping from 30% to about 19% between those versions. Aider's own
  reading is that complex formats make the model write worse code and
  follow the format less well.
- Caveat: these are old hosted GPT models in a chat editing tool, not a
  small open model in a bash loop. `whole` also spends a lot of output
  and context on large files, so it isn't free. The transferable claim
  is narrower: format complexity itself costs reliability, so don't
  add structure the parser doesn't need. UNVERIFIED for our loop.
- Fit: format failure. It's a reason to keep the required reply shape
  as plain as the parser allows.

### 5. Reject broken edits immediately and say what broke

- Source: SWE-agent paper, arXiv HTML. OPENED:
  https://arxiv.org/html/2405.15793
- What it changed: the edit command runs a linter. Invalid edits are
  discarded, select linter errors are shown with a snippet, and the
  agent is asked to try again. Malformed generations also trigger an
  error response asking the agent to try again, and past error
  messages except the first are omitted from history.
- Measured on coding tasks: yes, same ablation. Edit with linting
  reports 18.0%, edit without linting 15.0%, and no edit command
  10.3%.
- Caveat: the linting number is about syntax errors in edits, not
  about missing tool calls. The malformed-generation retry is
  described in the paper but isn't isolated in the ablation table I
  opened, so I can't give it an effect size.
- Fit: format failure, by analogy only. A specific error message that
  shows the expected shape is a different intervention from just
  counting to 3 and stopping. Whether our format error message does
  that is UNVERIFIED from doc33.

## Measured, but not on coding tasks

### 6. Few-shot examples as messages, not as a string in the system prompt

- Source: LangChain blog on few-shot prompting for tool calling.
  OPENED:
  https://www.langchain.com/blog/few-shot-prompting-to-improve-tool-calling-performance
- What it changed: zero-shot was compared with few-shot examples passed
  as messages and as one long string, on a query analysis dataset and
  on Multiverse Math, a multi-call tool task.
- Measured on coding tasks: no. Tool calling and math, with OpenAI and
  Anthropic models. The blog reports Claude 3 Sonnet going from 16%
  zero-shot to 52% with 3 semantically similar examples as messages on
  query analysis, and Claude 3 Haiku going from 11% with no examples to
  75% with 3 examples as messages on Multiverse Math. It also reports
  that 3 examples as messages usually did about as well as 9, and that
  messages usually beat strings.
- Caveat: vendor blog, hosted models, no coding tasks, and the gains
  are task specific. It supports trying a small number of examples in
  message form. It doesn't support expecting anything like those
  numbers here.
- Fit: format failure. Cost is context, so it trades against overflow.

### 7. Constrained decoding fixes structure, not understanding

- Sources: two arXiv papers on small models and structured output.
  Both OPENED:
  https://arxiv.org/html/2609.23742v1
  https://arxiv.org/html/2605.26128
- What it changed: grammar or schema constrained decoding masks tokens
  that would break the required structure.
- Measured on coding tasks: no. The first paper uses 14 structured
  output tasks across five models from 0.6B to 4B. It reports schema
  validity rising from a 78.6% to 92.9% range to 100% under constrained
  decoding, while content accuracy still lagged and multi-step function
  calling failures stayed. Its own summary is that schema conformance
  is necessary but not sufficient for semantic correctness.
- The second paper cuts the other way on accuracy. In its 15000
  generation main suite, hard answer-only schema decoding raised schema
  validity from 61.5% to 100.0% but lowered answer accuracy from 19.7%
  to 11.0%. In its calendar tool-call analogue, prompt-only JSON
  reached 91.5% executable accuracy and the same hard tool-call schema
  reached 48.0%, with both at 100.0% schema validity. Its suggested
  pattern is to reason free and constrain late.
- Caveat: neither paper is a coding agent loop, and they don't agree
  on the accuracy cost. What they agree on is the narrow point:
  constrained decoding can make output parse, and parseable isn't the
  same as right. If we force a tool-call envelope, we might trade
  `RepeatedFormatError` for valid-looking calls that do the wrong
  thing, and that trade would be invisible if we only count format
  errors. UNVERIFIED for our model.
- Fit: format failure, mechanically. It doesn't fix overflow, and a
  tight grammar around a bash command is a much harder design than a
  grammar around a JSON envelope.

### 8. GBNF grammars in llama.cpp

- Source: llama.cpp GBNF guide. OPENED, but it's a fork copy, not the
  official repo page:
  https://raw.githubusercontent.com/isaac-mcfadyen/llama.cpp/master/grammars/README.md
- The official ggml-org grammar page is NOT OPENED. I didn't get it
  from search results, so I'm not summarizing it from memory.
- What the opened copy says: GBNF defines formal grammars to constrain
  model outputs in llama.cpp, for example to force valid JSON. Grammars
  are supported in the cli, completion, and server tools. In
  llama-server they can be passed as a `grammar` body field on
  completion endpoints, and JSON schemas can be converted to grammars.
  It warns that the JSON schema isn't injected into the prompt, so the
  model has no visibility into it unless the prompt describes the
  structure, and it notes performance gotchas with some grammar shapes.
- Measured on coding tasks: no. This is documentation, not a result.
- Fit: format failure, if a grammar can express the reply shape we
  need without strangling the bash command inside it. That's
  UNVERIFIED, and the fork copy means the exact field names should be
  checked against the version we run before anyone relies on them.

## Anecdotal or unmeasured in the sources I opened

### 9. Bash only, no tool-calling interface

- Source: mini-SWE-agent documentation. OPENED:
  https://mini-swe-agent.com/v1/
- What it changed: the agent has no tools other than bash, doesn't use
  the tool-calling interface of the model, keeps a completely linear
  history, and runs each action as an independent subprocess. The docs
  say this means it can run with literally any model.
- Measured on coding tasks: the docs report a score above 74% on
  SWE-bench Verified, and the news line on the same page attributes
  74% to Gemini 3 Pro. That's a frontier hosted model. It isn't
  evidence that bash only helps a small open model, and the docs don't
  present a small-model comparison.
- Fit: both, in principle. One action shape is simpler to emit than a
  menu of tools, and there's no tool schema eating context. But a
  linear history is exactly what grows until overflow, so this design
  needs the truncation and collapsing tricks above to survive a small
  window.

### 10. Use the model's native tool format

- Source: Qwen function calling documentation. OPENED:
  https://qwen.readthedocs.io/en/stable/_sources/framework/function_call.md.txt
- What it says: Qwen recommends Hermes-style tool use for Qwen3 to
  maximize function calling performance, tools should be described
  with JSON Schema, and for reasoning models like Qwen3 it isn't
  recommended to use a tool call template based on stopwords, such as
  ReAct, because the model may output stopwords in the thought section
  and that can cause unexpected behavior in tool calls.
- Measured on coding tasks: no numbers in the part I opened. It's an
  official recommendation, not a benchmark.
- Fit: format failure. If our replies are parsed as tool calls, a
  mismatch between the template we send and the format the model was
  trained to emit is a plausible cause of no-tool-call replies. That's
  a hypothesis, UNVERIFIED from doc33, which doesn't say which format
  we're using.

### 11. Keep irrelevant context out, and be careful with repo maps

- Source: Aider file editing problems page. OPENED:
  https://aider.chat/docs/troubleshooting/edit-errors.html
- What it says: filling the window with irrelevant code or conversation
  can confuse the model. It claims that above about 25k tokens of
  context, most models start to become distracted and less likely to
  conform to the system prompt. It advises adding only files that need
  editing, dropping files that aren't needed, and clearing history to
  help the model focus. It also says weaker models are more prone to
  disobeying system prompt instructions, most local models are barely
  capable of working with Aider, and quantized local models are more
  likely to have editing problems.
- Measured on coding tasks: no numbers on this page. The 25k token
  claim is anecdotal as presented, with no study cited on the page I
  opened. I won't treat it as a threshold.
- The Aider repository map article is NOT OPENED, so I'm not
  summarizing its claims here.
- Fit: overflow and format failure both, if the anecdote holds.
  Less context means slower growth and, reportedly, better format
  compliance. The second half is UNVERIFIED.

### 12. Step budget reminders

- Source: Haystack hooks documentation. OPENED:
  https://docs.haystack.deepset.ai/reference/3.5/hooks-api
- What it changed: a hook adds a reminder before each of the last few
  model calls, telling the model how many steps are left and asking it
  to wrap up. On the last step it asks for the final answer directly.
  The default is to start reminding within 3 steps of the limit.
- Measured on coding tasks: no. It's framework documentation. The docs
  themselves say the model can still ignore the reminder, and suggest
  pairing it with a hard stop.
- Fit: overflow, indirectly. A reminder only helps if the model
  responds by editing and submitting instead of exploring. It doesn't
  shrink history, and the reminder itself adds tokens. UNVERIFIED.

## What maps to our two failures

Overflow, in order of how direct the mechanism is:

1. Cap each observation. Already in use in v4 at 4000 chars per doc33,
   with a confounded signal. The SWE-agent viewer and search caps are
   measured support for bounding observations in general, not for our
   specific cap.
2. Collapse old observations. Not mentioned in doc33, so whether it's
   in use is UNVERIFIED. Measured on SWE-bench Lite with a large model.
3. Keep irrelevant files and history out. Anecdotal in the Aider page I
   opened. Whether we're doing this is UNVERIFIED from doc33.
4. Step budget reminders, plus a hard step limit. Unmeasured in the
   source I opened. Doc33 job 9 already proposes a step limit arm, so
   this is planned work, not a new idea from this note.

Format failure, in order of how direct the mechanism is:

1. Match the model's native tool format. Official Qwen recommendation,
   unmeasured. Whether we're mismatched is UNVERIFIED from doc33.
2. One short demonstration or a few examples as messages. Measured on
   coding tasks in SWE-agent and on non-coding tool tasks in the
   LangChain blog. Costs context, so keep it short. Whether we already
   include an example is UNVERIFIED from doc33.
3. Keep the required reply shape plain. Measured in Aider's edit format
   benchmark with old hosted models. Already partly in use if our loop
   is bash only, which doc33 implies but doesn't state outright, so
   that's UNVERIFIED too.
4. Specific format error feedback with a retry, instead of only
   counting errors. Described in SWE-agent, not isolated in its
   ablation. Doc33 says we stop after 3 consecutive format errors, and
   job 3 and job 8 already cover raising that limit.
5. Constrained decoding with a GBNF grammar. Measured to fix structure
   on structured output tasks, with conflicting evidence on accuracy
   cost, and no coding loop evidence. Biggest design change on this
   list, and the one most likely to hide wrong-but-valid calls.

## Already in use, per doc33 only

- Tool output shortened from 10000 to 4000 chars in v4. Confounded with
  a prebuilt llama.cpp binary and with run to run variance at n=6.
- A format error limit that ends runs as `RepeatedFormatError` after 3
  consecutive format errors.
- A mini-swe-agent style loop. Doc33 doesn't spell out the prompt, the
  tool format, whether there's a demonstration, or whether history is
  collapsed, so all of those are UNVERIFIED here rather than assumed.

## Sources

OPENED:

- https://arxiv.org/html/2405.15793
- https://aider.chat/docs/benchmarks.html
- https://aider.chat/docs/troubleshooting/edit-errors.html
- https://www.langchain.com/blog/few-shot-prompting-to-improve-tool-calling-performance
- https://arxiv.org/html/2609.23742v1
- https://arxiv.org/html/2605.26128
- https://raw.githubusercontent.com/isaac-mcfadyen/llama.cpp/master/grammars/README.md
  (fork copy of the GBNF guide, not the official repo)
- https://mini-swe-agent.com/v1/
- https://qwen.readthedocs.io/en/stable/_sources/framework/function_call.md.txt
- https://docs.haystack.deepset.ai/reference/3.5/hooks-api

NOT OPENED, and not summarized from memory:

- The official ggml-org llama.cpp grammar page. Search only surfaced
  fork and mirror copies.
- The Aider repository map article.
- A small model few-shot tool adaptation paper that showed up in
  search results. I didn't open it, so none of its numbers are used
  above.
