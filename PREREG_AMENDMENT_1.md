# PREREG AMENDMENT 1 (dated 2026-12-14, adopted by the owner in chat: "yes")
Appended to PREREG.md, which is NOT edited (sha256 8c967d40... unchanged). Where this file is stricter or more explicit, it governs. Sealed set not yet scored when adopted. Source: Muse red-team review, triaged.

## Clarifications of what the prereg already intends (recommend adopting as one dated amendment)
1. Count EVERY subscription token from task creation to acceptance, per arm: planner, reviewer, rescue, retry, subagent sessions. No session excluded by name.
2. Tokens per accepted change = all tokens on all dispatched tasks in the arm / that arm's accepted count (pooled, not a mean of per-task ratios). Failed and retried attempts count.
3. Freeze a hashed list of the 14 tasks and starting commits before dispatch; isolated copies per arm; no splitting, swapping or reordering after any result.
4. Each arm names exact model, version, prompt, settings, budget before dispatch. Any change = a new arm. Report every arm tried.
5. Screening tasks never overlap the final 14; no prompt, script or model change after final dispatch starts. (Already how S8 and S10 are planned; make it explicit.)
6. Opus review: blind to the arm, one frozen packet and prompt, cannot edit the change, no re-review after a fail.
8. Per-arm timeout fixed before dispatch; every dispatch counts; rerun only under a preset outage rule that applies to all arms.
9. Any rescue model call, manual edit or human hint beyond the frozen packet means NOT accepted for that arm.
10. Zero accepted changes cannot win; the pass gap is counted out of the original 14.
11. Fix the McNemar threshold and the "can't tell" rule before dispatch. (Proposed: p below 0.05 exact two-sided, floor reachable only with enough discordant pairs; see longitudinal resolutions.)

## Reporting rules (adopted as reports, not gates) rules (not gates)
7. Defects judged on preset criteria without arm outcomes; dropped tasks stay in the 14 for the pass gap; ALSO report the win with dropped tasks counted as failures for every arm.
12. Keep 1/1/1/1 as the stated total; ALSO report cost units from `bin/ratios.json` as a sensitivity check. I would NOT make the win depend on those ratios until they are verified against the pricing page (all entries are marked verified:false). Muse's version makes it a gate; that is stricter and optional, the owner decides.

