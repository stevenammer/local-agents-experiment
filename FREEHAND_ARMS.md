# FREEHAND_ARMS (DRAFT, exploratory, 2026-12-14). Owned by S8 (scaffold). Frozen PREREG untouched.

Source: microsoft/FreeHand README read 2026-12-14 (MIT, alpha, no sandbox; one bash tool, ~200-word descriptive prompt, per-turn resource meter, model-set command timeouts, model-managed context). Authors' own numbers, not replicated. Their table says the minimal harness helps frontier models (Opus 5.5 61.9 vs 54.9) and HURTS mid-tier ones (Sonnet 5.5 34.9 vs 41.6). Qwen 35B-A3B is mid-tier, so the default prediction is "structure helps us". We test, we do not assume.

## Do not do
- Install Freehand on the host, or give it any credentials or private repos. Ideas only; if ever run, disposable container, no secrets.
- Change arm A (Sonnet, stock). The authors' data says stock wins for Sonnet.

## Ideas to steal, one variable each, paired on the same 6 screening tasks, same model/config hash otherwise
| Arm | Change vs baseline K (mini-swe-agent as run) | Why |
| F0 | none (baseline, already scored) | control |
| F1 | append a one-line meter to each observation: step n of limit, context tokens used of 65536, elapsed seconds | Freehand's meter; may stop runaway loops and the 32k/64k context crashes |
| F2 | shorten the instance/system prompt to a descriptive ~200 words, no rules | tests "thin prompt" on a mid-tier model; expected to hurt |
| F3 | add one sentence: read files selectively (grep, head, sed -n) not whole files | cuts context use; cheapest |
Order: F1, F3, then F2. Each is one config change in the Kaggle batch notebook.

## Scoring (set now, before any run)
- Outcome: vault pass per task (screening, so called "vault pass", never "accepted").
- Secondary: steps, total tokens through the local server, wall time, context peak, crashes.
- Paired per task vs F0; report all, including negatives. 6 tasks = direction only, no p-values claimed (floor 0.0625 at N=5).
- A variant moves forward only if it passes at least as many tasks as F0 AND cuts steps or tokens; it then re-runs once more before anything touches S8's real set.
- Runs only after the K and Colab batches finish (GPU in use). Counts against the one-config-per-round rule in the extensions plan.

## Also testable on the laptop 9B lane (free, nightly)
F1 and F3 as prompt additions on the 9B coding tasks, after the reasoning-cap and format-miss diagnosis.
