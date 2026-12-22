# The worker workflow

How the owner's AI workers get jobs, do them and hand results back. Written Dec 22, 2026 from how it runs today. PROCESS.md covers the experiment loop itself (vault scoring, gates, preregistration); this file covers who does what and how work moves between them. Update it when the setup changes.

## The idea in one paragraph

One orchestrator (Claude, in the owner's assistant app) plans the work, writes it down as jobs, checks every result, and refills the jobs. The workers never get custom instructions from the owner. Each worker has one standing job file in the owner's Google Drive, and the owner gives it the same one-line instruction every time. The orchestrator keeps those files full, so nobody sits idle and nobody has to remember which job comes next.

## Who's who

| Worker | What it's good at | How it starts |
|---|---|---|
| **Orchestrator (Claude)** | Planning, red-teaming, checking returns, writing jobs, keeping the tracker and plan | Runs in the owner's assistant app; an hourly check also looks at Drive |
| **Claude Code** | Heavy build work on the laptop: repos, tests, Android builds | Owner pastes the fixed line |
| **Codex** | Build work on the laptop, test runs, rehearsals | Owner pastes the fixed line when it has quota |
| **Gemini** | Research from official sources, fact checks | Owner pastes the fixed line (it doesn't check Drive on its own) |
| **Instinct** | Hidden acceptance tests and reviews; never fixes code | Owner pastes the fixed line (it doesn't check Drive on its own) |
| **Muse** | Free worker: research, drafts, small tools, single-file builds | Checks Drive on its own |
| **Dots** | Free worker: link checks, fact checks, research; backup for Codex | Checks Drive on its own (about every 30 minutes) |
| **Kaggle, Colab, local models** | Long model runs on free or included compute | Never start on their own. Claude Code or Codex launches and watches them |

## The standing job files

Each worker has one plain markdown file in Drive root. The name never changes:

`NEXT_CLAUDE_CODE.md`, `NEXT_CODEX.md`, `NEXT_GEMINI.md`, `NEXT_INSTINCT.md`, `NEXT_MUSE.md`, `NEXT_DOTS.md`

Three more hold run specs only, and nobody pastes anything for them: `NEXT_KAGGLE.md`, `NEXT_COLAB.md`, `NEXT_LOCAL.md`. A Claude Code or Codex job points at them and does the launching.

Every job file has the same shape:
- **How this file works:** do every job marked OPEN, top to bottom; skip HOLD and DONE; save each return to Drive root under the name the job gives (it starts with the job ID), stamped READY FOR CLAUDE with the date and time; for a stuck job, save a one-line JOBID_BLOCKED.md saying why and move on. Workers never edit the job file, because several of them can't edit a plain file in Drive. The orchestrator and the hourly check mark jobs DONE when they refill it.
- **Rules for every job:** don't deploy, don't push to a public repo, don't send, post, apply, sign in, sign up or spend, unless the job says it's the owner's step. Public sources and synthetic data only. No secrets, keys, phone numbers or personal details in any file.
- **Done and checked:** what came back last round and whether it held up.
- **The jobs:** each has a goal, where to work (repo, branch, file), an acceptance test, a return file name and, for Codex jobs, a fallback.

Files are plain markdown, not Google Docs, because the free workers can't open Google Docs.

## The fixed paste lines

The owner pastes the same line every time, swapping in the worker's file:

```
Open NEXT_CODEX.md in my Drive root and do every open job in order. Save each return to Drive root with the job ID in its name.
```

Muse and Dots need no paste; they find their file on their own.

## The loop

1. **The orchestrator writes or refills** the job files. Drive's connector can't rewrite a file's contents, so a refill is a new file under the same name, and the old copy goes to the trash.
2. **The owner starts** Claude Code, Codex, Gemini and Instinct with the fixed line. Muse and Dots pick up their files themselves.
3. **Workers save returns** to Drive root, stamped READY FOR CLAUDE.
4. **The orchestrator checks every return** against its job: reads the file, re-runs or spot-checks claims against the source, and notes what holds and what doesn't. A return counts only after this check.
5. **The orchestrator refills** each file with the next jobs, moves done work to "Done and checked", and tells the owner only what came back, what needs them, and which workers to start.
6. **An hourly check** repeats steps 4 and 5 so no worker sits idle between the owner's messages.

## Long runs: Kaggle, Colab and local models

- Codex launches the Kaggle runs and watches them; Claude Code launches the Colab runs. The local model jobs are split between them by run, so the two never collide on the same machine.
- Each launch job says: start it, check it about every 15 minutes, save the result when it ends or hits its cap.
- Free or included compute only. If a run can't start (no token, not signed in, quota gone), the job is marked BLOCKED with the one step the owner has to take.
- Every eval starts with an instrument check: a run only counts if the model loaded, had room, and gave an answer the scorer could read (see the "broken ruler" finding in README).

## When Codex runs out

Before stopping mid-job, Codex writes `CODEX_STOPPED_<job>.md` to Drive root saying where it stopped. Dots checks for those files first and finishes the job from that point using `NEXT_CODEX.md`.

## Avoiding collisions

- One worker per work folder. When a job moves from one worker to another, the job file says so, and the first worker is told to stop and leave its partial work on a separate branch.
- Workers commit to local branches only. Pushes happen only when the owner has said yes for that push, and a public push gets a secrets and personal-details scan first.
- A worker that needs a decision writes a question file to Drive (for example `ASK_..._FROM_CLAUDE_CODE.md`), and the orchestrator answers inside that worker's job file.

## Always the owner's step

No job ever does these for the owner, and no worker is told it can:
- deploying anything
- pushing to a public repo or merging a pull request without the owner's yes for that push
- sending, posting or publishing anything (messages, applications, social posts)
- spending money, starting a paid plan, or opening a new account
- installing anything on the owner's phone or tablet
- signing, agreeing to terms, or submitting forms that speak for the owner
- answering a sign-in or security check

## Other pieces

- **Master plan and tracker:** a dated plan and one tracker sheet (jobs, outreach, speaking, leads) live in the owner's Drive and are updated as answers come in.
- **Dispatch board:** the older per-day board of paste lines. The standing job files replaced it on Dec 22, 2026.
- **Two copies of everything:** Drive holds the raw returns. GitHub holds sanitized notes only (see PROCESS.md).
