# Qwen sampling defaults (MUSE QUEUE 8, job 3)

These are the model card's recommended sampling values for
Qwen3.6-35B-A3B, copied verbatim. They're recommendations from the
card, not measurements, and they haven't been tested here. Don't
cite them as optimal for this project.

## Source status

- OPENED Dec 14, 2026: https://huggingface.co/Qwen/Qwen3.6-35B-A3B
  That's the official Qwen model card. The sampling block sits
  under "Using Qwen3.6 via the Chat Completions API".
- NOT OPENED: any Unsloth quant card, any GGUF repo card, and the
  llama.cpp server docs. Whether a quant card repeats these values
  or changes them is UNVERIFIED here, and whether llama.cpp honors
  every parameter below is also UNVERIFIED here.

## Verbatim from the card

Quoted as opened, including the card's own framing:

> We recommend using the following set of sampling parameters for generation
>
> - Thinking mode for general tasks: `temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0`
> - Thinking mode for precise coding tasks (e.g. WebDev): `temperature=0.6, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0`
> - Instruct (or non-thinking) mode: `temperature=0.7, top_p=0.80, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0`
>
> Please note that the support for sampling parameters varies according to inference frameworks.

The card also says, quoted as opened:

> Qwen3.6 models operate in thinking mode by default, generating thinking content signified by `<think>\n...</think>\n\n` before producing the final responses.

## The same values as a table

| Mode | temperature | top_p | top_k | min_p | presence_penalty | repetition_penalty |
|---|---|---|---|---|---|---|
| Thinking, general tasks | 1.0 | 0.95 | 20 | 0.0 | 1.5 | 1.0 |
| Thinking, precise coding tasks | 0.6 | 0.95 | 20 | 0.0 | 0.0 | 1.0 |
| Instruct (non-thinking) | 0.7 | 0.80 | 20 | 0.0 | 1.5 | 1.0 |

That's three sets, not four. Some mirror and quant cards seen in
search results list a fourth set for instruct mode reasoning
tasks. That set isn't on the official card I opened, so it isn't
in this file. If it came from an older card revision, that's
UNVERIFIED, and it shouldn't be used on the strength of a mirror.

## Filling the SAMPLING_SWEEP_DRAFT.md blanks

The queue 5 draft left these blanks: `T_default`, `top_p_default`,
plus top-k, min-p, penalties, seed handling, and thinking mode,
all to be recorded from the actual server config. This card fills
only part of that, and it's important not to overclaim:

- What the card gives: a recommended candidate default for a
  coding agent in thinking mode, namely temperature 0.6, top_p
  0.95, top_k 20, min_p 0.0, presence_penalty 0.0, and
  repetition_penalty 1.0. If the sweep adopts the card's precise
  coding set as S0, those are the numbers to freeze.
- What the card doesn't give: the values the local server actually
  runs today. `T_default` and `top_p_default` in the draft mean
  the recorded current default, and only the server config or the
  harness config can supply them. They're still UNVERIFIED until
  somebody reads that config. Don't backfill them from this card
  and call them the current default.
- Thinking mode: the card says thinking mode is the model's
  default, quoted above. Whether the local server and chat
  template preserve that default is UNVERIFIED here.
- Seed handling: the card block quoted above doesn't mention
  seeds. That blank stays open.
- Framework support: the card warns that support varies by
  inference framework, quoted above. Which of top_k, min_p, and
  presence_penalty the local llama.cpp build honors, and under
  what parameter names, is UNVERIFIED in this job.

## One consequence for the draft arms

The draft's placeholder arms were temperature 0.2, temperature
1.0, and top_p 0.9, chosen without a source. Against the card's
precise coding set, temperature 1.0 is the card's general thinking
value, not a random warmer point, and top_p 0.9 sits between the
card's 0.95 and 0.80. That's context for whoever freezes the
sweep, not a recommendation to change the arms. The draft stays a
draft until a human freezes it.
