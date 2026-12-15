# Retry and verify design

Design only, no code, and I haven't built or tested any of it. I didn't open an external source, so there's nothing to mark OPENED. Local context read: doc 26, which says the hidden vault on the laptop decides pass or fail, scoring happens after the lane produces a patch, and 14 sealed tasks stay unopened until after screening. This design keeps that boundary intact. The one rule everything else serves: the free lane may see public tests and its own failures, and it must never see hidden tests, hidden test names, hidden failure text, or any signal derived from them.

## The loop

1. Attempt one runs as today: task text plus the repo at the parent commit, in the lane's own worktree, producing a patch and a trajectory.
2. A public verify step then runs only what's already visible to the agent: tests that ship in the repo at that commit, plus any reproduction script the agent itself wrote. It records pass or fail, the exact command, the exit code, and a trimmed excerpt of public output only.
3. If public verify passes, stop. Don't retry a publicly passing run to chase a hidden result you can't see; that chase is exactly how hidden information starts leaking into decisions.
4. If public verify fails, retry with a fresh context containing the task, the prior patch, and the public failure excerpt. The retry cap is fixed before the batch starts. My suggested starting cap is one retry, but that's a design choice for a human to set, not a finding; whether any retry helps these tasks is UNVERIFIED.
5. Each retry starts from a clean worktree at the same parent commit, with the prior patch applied or rewritten in the open. Retries must not accumulate unrecorded edits, or the final patch can't be attributed to a known attempt.
6. Every attempt counts: steps, local tokens, and wall time are summed across attempts and reported per task, retries included, so a retry win never looks free. This matches the token accounting note's rule against hiding retries.
7. Vault scoring stays on the laptop after the lane finishes the whole batch. A vault fail never triggers another lane retry in the same batch. If a later batch reruns a task, that's a new, disclosed decision, and the earlier vault result must not be fed to the lane.

## Leak risks and how the design avoids them

- **Feedback leak.** Feeding back vault failure text, test names, or even which hidden test failed lets the agent overfit to the vault. Avoided by feeding back public output only and scoring after the batch ends.
- **Selection leak.** Retrying only tasks that failed the vault leaks the vault result through the choice of what gets retried, even if no text is shared. Avoided by deciding retries from public verify alone, before any vault scoring happens.
- **Repo leak.** Hidden tests sitting in the worktree, the image, a mounted folder, or the prompt would be readable by an agent with shell access. Avoided by a clean checkout at the parent commit and an explicit check that no vault path is readable from the lane environment. That check itself is part of the design, not an assumption; I haven't verified the current lane setup passes it, so treat it as UNVERIFIED until somebody tests it.
- **Metadata leak.** Telling the agent how many hidden tests exist, how long they took, or how close it got is still information about the vault. Avoided by sending no counts, names, timings, or scores from the vault side, in either direction, during the batch.
- **Prompt leak across tasks.** If a retry prompt template is edited mid-batch based on vault results from earlier tasks, later tasks inherit hidden information. Avoided by freezing the template for the batch and logging its exact text in the receipt.
- **Public overfitting.** Not a leak, but the nearest quality risk: the agent fixes the public test and breaks the real bug, or edits public tests to pass. Guards: the vault still decides, the patch is checked for touches to test files before scoring, and retry counts are reported beside pass counts so gaming public tests shows up as cost without benefit.
- **Cost leak.** Retries can quietly double GPU time and local tokens. Guards: fixed retry cap, step cap per attempt, and per-task reporting that includes every attempt.

## Open choices for a human

- Retry cap: one retry is my suggestion, UNVERIFIED as the right number. Test retry versus no retry as exactly one change, same tasks and caps, before raising it.
- The public test command per repo. If it's wrong, slow, or flaky, the loop retries for the wrong reason. Record the exact command in the receipt so a bad choice is visible after the fact.
- How much public failure output to feed back. Too little and the retry is blind; too much and it eats the context budget. That's a tradeoff to set deliberately, not a number I can derive here.
- Whether a retry gets the prior trajectory or only the prior patch and failure excerpt. Patch plus excerpt is the leaner default and the one described above; full trajectory is UNVERIFIED as better and costs more context.
