# Qwen3 tool call format through llama-server (MUSE QUEUE 10, job 6)

Verdict: Qwen3's own docs recommend Hermes style tool use, with the
tool definitions rendered into the prompt by a chat template and the
model replying with a call that a parser turns into structured
`tool_calls`. Through llama-server, that path needs the Jinja template
engine and a template that actually knows about tools. The failure
modes that produce a "no tool call" reply are mostly boring ones: the
template never rendered the tools, the template wasn't recognized so
the generic handler took over, the reply was cut off before the call,
or the model just didn't follow the format. Official docs and issues
only in this file, so anything I couldn't source that way is marked
UNVERIFIED instead of filled in.

## Source status

- OPENED Dec 14, 2026:
  https://qwen.readthedocs.io/en/stable/_sources/framework/function_call.md.txt
  That's Qwen's official function calling guide for Qwen3.
- OPENED Dec 14, 2026:
  https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md
- OPENED Dec 14, 2026:
  https://raw.githubusercontent.com/ggml-org/llama.cpp/b11406/tools/server/README.md
  Flag defaults from this are pinned to build tag b11406, not to
  whatever build a given run used.
- OPENED Dec 14, 2026:
  https://mini-swe-agent.com/latest/advanced/yaml_configuration/
  Only for the output limit case in its format error template.
- NOT OPENED: any Qwen3 model card or tokenizer config on Hugging
  Face, the GGUF metadata of the model actually served, and llama.cpp
  issues about Qwen3 specifically. So the exact template inside a
  given GGUF is UNVERIFIED here, and so is any claim about how a
  specific quant behaves.
- Search results that weren't official weren't used as evidence.

## The format, as far as official sources pin it

Qwen's guide says it plainly: "We recommend using Hermes-style tool
use for Qwen3". It also says the Qwen3 chat template in
`tokenizer_config.json` already includes support for that style, and
that in their vLLM example a Hermes tool call parser does the
extraction. The parsed result carries a function name and an
arguments field that's a JSON formatted string, not a JSON object.

What the opened Qwen guide doesn't do is print the raw on the wire
syntax the model emits. So the exact tag layout is UNVERIFIED from
that source alone, and I won't reconstruct it from memory. The safe
statement is: Hermes style, template rendered, arguments as a JSON
string after parsing.

On the llama.cpp side, the function calling doc says OpenAI style
function calling is used in llama-server when it's started with the
`--jinja` flag. Its native format list names Hermes 2/3 and Qwen 2.5,
plus Qwen 2.5 Coder. It doesn't name Qwen3 in the list I opened, and
the template table I opened has no Qwen3 rows. That doesn't prove
Qwen3 is unsupported. It means native handler support for Qwen3 is
UNVERIFIED from the opened doc, and the doc's own fallback applies:
when the template isn't recognized, you get the generic handler, and
the log says `Chat format: Generic`.

The server README at b11406 says `--jinja` defaults to enabled, and
`--chat-template` defaults to the template from the model's metadata.
So on a current build, passing `--jinja` explicitly is belt and
braces. On an older build it may be required. Which build the batch
used is UNVERIFIED here, so keep passing it.

## Known failure modes that look like "no tool call"

1. The template doesn't know about tools. The llama.cpp doc's usage
   section starts with a warning to make sure the model has a tools
   enabled template, and it tells you to verify through the `chat_template`
   or `chat_template_tool_use` properties at `/props`. If the GGUF
   ships a stripped template, or someone overrides it with a plain
   chat template, the tools never reach the prompt and the model
   answers in prose. That's the first thing to check, because it's
   silent.

2. The generic handler takes over. Per the opened doc, an unrecognized
   template falls back to generic support, which may consume more
   tokens and be less efficient than a native format. A generic path
   that's less efficient is also a path where a small model has more
   room to drift into prose. The token and efficiency part is from
   the doc. The drift part is my inference, labeled as such.

3. The reply gets cut off before the call. Qwen3 in thinking mode
   generates thought first, then the call, per Qwen's guide. If the
   output budget runs out during the thought, no call ever appears.
   Mini-swe-agent's own format error template has a special case for
   exactly this, keyed on `finish_reason` being `length`. Check the
   finish reason before blaming the template.

4. Malformed calls that can't be parsed. Qwen's guide warns that tool
   calls can be generated but malformed, and that production code
   should be ready to parse defensively. A malformed call that the
   server can't parse doesn't become structured `tool_calls`, so the
   agent sees prose, or nothing usable, and counts a format error.

5. The model just doesn't follow the protocol. Qwen's guide is blunt
   that generation isn't guaranteed to follow the protocol even with
   proper prompting and templates. It also warns against stopword
   based tool templates for reasoning models, because the model may
   emit the stopword inside its thought section. Hermes style is
   their recommended path partly for this reason.

6. Thinking mode left on with a tight budget. Qwen's guide shows
   `enable_thinking` as a chat template kwarg, defaulting to true in
   their example. Whether llama-server passes that kwarg through for
   a given template is UNVERIFIED here. But if thinking is on and the
   output budget is small, failure mode 3 gets more likely.

## What to check in a real trajectory

- Server log: does it say `Chat format: Generic`, or a native format?
- `/props`: does `chat_template_tool_use` show a tools aware template?
- The failed reply itself: prose only, a malformed call sitting in
  content, or a thought that ran into the output limit?
- `finish_reason` on the failed reply: `length` points at budget,
  anything else points at template or model behavior.

Those four checks separate the failure modes above without guessing.
Until they're run against the real server, which mode caused the
queue's `RepeatedFormatError` runs is UNVERIFIED.
