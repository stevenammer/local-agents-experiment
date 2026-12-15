# Verify litellm overflow mapping (MUSE QUEUE 10, job 4)

Verdict: yes. Current litellm source has an explicit substring check
for llama.cpp's overflow wording, and the OpenAI style mapping path
raises `ContextWindowExceededError` when that check matches. That
closes the queue 9 UNVERIFIED flag for current litellm on `main`, with
one caveat that matters: the version installed in the batch wasn't
checked, so whether the runs used a build with this check is
UNVERIFIED. Doc 33's real data, where `ContextWindowExceededError`
did show up in real trajectories, is consistent with the mapping
working in those runs, but it doesn't prove which line of code did it.

## Source status

- OPENED Dec 14, 2026:
  https://github.com/BerriAI/litellm/blob/main/litellm/litellm_core_utils/exception_mapping_utils.py
  Read on `main`, no commit hash visible, so it isn't version pinned.
- OPENED Dec 14, 2026:
  https://docs.litellm.ai/docs/exception_mapping
- NOT OPENED: the llama.cpp server source, the installed litellm
  version in the Kaggle batch, and the mini-swe-agent model class in
  this job. Queue 9 already opened the model class and found
  `ContextWindowExceededError` in its abort list, so that hop isn't
  re-verified here.
- The docs page's own code links point at old `litellm/utils.py`
  snapshots. Those were opened and they're stale, so don't use them
  as evidence for current behavior.

## The mapping, quoted

The checker lists known overflow substrings, and one entry is
llama.cpp's exact wording. Quoted as opened, trimmed to the deciding
lines:

```python
            "exceeds the available context size",  # llama.cpp/Lemonade
```

The check itself is a lowercase substring match, quoted as opened,
trimmed:

```python
        for substring in known_exception_substrings:
            if substring in _error_str_lowercase:
                return True
```

And the OpenAI style mapper raises the special error when the checker
matches, quoted as opened, trimmed:

```python
        elif ExceptionCheckers.is_error_str_context_window_exceeded(error_str):
            raise ContextWindowExceededError(
```

Order matters here. That branch sits before the generic status code
handling, where a plain 400 would become `BadRequestError`. So an
HTTP 400 whose error text contains "exceeds the available context
size" doesn't fall through to the generic 400 case. It becomes
`ContextWindowExceededError` first.

The docs agree with the code. They list the error as a 400 subclass
of `BadRequestError`, and their provider table marks it as raisable
for `openai`, `custom_openai`, and `openai_compatible_providers`,
which is the family a local llama-server endpoint would normally be
configured as. Which provider string the batch actually used is
UNVERIFIED here.

## What this closes, and what it doesn't

Closed: the queue 9 question of whether litellm can map llama-server's
400 overflow response onto `ContextWindowExceededError` at all. In
current source it does, by name, with a comment saying llama.cpp.
That's about as direct as evidence gets.

Still UNVERIFIED:

- The installed litellm version in the batch, and whether it contains
  this substring. If a run ever shows a generic `BadRequestError` on
  overflow instead, version is the first thing to check.
- Whether the error string litellm receives always contains the
  message text. The check matches on the error string, so a setup
  that strips the body before litellm sees it would break the match.
  Nothing opened here shows that happening.
- The other llama.cpp overflow wording. Queue 9's secondary source
  reported a second message shape, and it isn't in the substring list
  quoted above. If the server ever sends that shape instead, this
  check wouldn't catch it by that phrase. That's UNVERIFIED from
  primary source, since the server source wasn't opened.

## Reading trajectories with this in hand

`exit_status` of `ContextWindowExceededError` means litellm raised
that class and mini-swe-agent recorded the class name, per queue 9's
reading of the agent code. It doesn't mean the patch is empty, and
doc 33 confirms a non-empty patch can survive it. So the class tells
you why the loop stopped, and the patch bytes tell you whether
there's anything to score. Keep those as separate facts, which is
what job 1's new classes do.
