# Sealed task protocol (queue 8, job 9)

This protocol keeps the 14 sealed tasks out of every lane, every Muse
doc, and every public file until screening ends and the owner freezes
the setup for the sealed run. It is a procedure, not proof that the
sealed set is clean today. Whether it has been followed so far is
UNVERIFIED in the files I read for this job.

## What counts as sealed material

Treat all of these as sealed, not just the task text:

- the 14 task ids, titles, issue text, and spec packets;
- the repo state each task starts from, if naming it identifies the task;
- the fix, the fix commit, and any file list taken from the fix;
- the hidden tests, their file paths, and their expected values;
- any prompt, trajectory, patch, score, or log from a sealed run;
- any list, hash manifest, or pattern file that names sealed ids.

The 6 screening tasks aren't sealed. Anything that mixes screening and
sealed material in one file, folder, dataset, or upload is sealed
until the sealed part is removed and the removal is checked.

## Where sealed material may live

1. It lives in one private place the owner controls, with a recorded
   hash of the sealed set. That's the contamination checklist's rule,
   and it doesn't say which place, so the place itself is UNVERIFIED
   here and the owner has to name it.
2. It doesn't live in the public repo, a public dataset, a public
   kernel, an issue tracker, a newsletter draft, or a Muse queue doc.
3. Muse docs get counts and procedures only: 14 sealed, 6 screening,
   pass counts after scoring is allowed. They don't get ids, titles,
   repos paired with tasks, fix details, or hidden test paths.
4. A lane gets a sealed task only at the sealed run, only the task it
   is running, and only after the freeze. It doesn't get the other 13,
   the hidden tests, or the fix. If a lane can't run that way, it
   doesn't run sealed tasks.
5. Screening uploads carry screening material only. A screening batch
   that needs a shared helper gets the helper without sealed ids,
   sealed paths, or sealed fixtures baked in.

## Rules for every lane

- Kaggle and Colab: kernels and datasets stay private, and the upload
  folder is checked before it leaves. Private isn't enough by itself,
  because a private upload still puts the material on someone else's
  machine. It only carries what that run needs.
- Local lane: sealed material doesn't go into a prompt, a config, or a
  trajectory folder that later gets shared, quoted, or uploaded for
  debugging.
- Frontier lane: sealed material doesn't go into a planning or review
  prompt before the sealed run. If the frontier model writes specs for
  sealed tasks at the sealed run, that's part of the treatment and it
  gets logged as such. It doesn't happen during screening.
- Muse lanes: no sealed ids or content in queue docs, outputs, logs,
  or code fixtures. Fake fixtures stay fake and say so, the way the
  queue 7 fixtures do.
- Internet: a run that can reach the internet can in principle reach
  the original fix. Whether egress is blocked or logged on each lane
  is UNVERIFIED in what I read, so don't claim a sealed result is
  clean until that's checked per lane. Grep saved trajectories for
  network commands and URLs after every run.

## Checklist for every upload

Run this before anything is uploaded to a kernel, a dataset, a repo,
Drive, or a public file. If any box can't be checked, the upload
doesn't go.

- [ ] I listed every file in the upload, including hidden files, and
      I know why each one is there.
- [ ] No sealed task id, title, issue text, spec, fix, fix commit, or
      hidden test path appears in any file, file name, folder name,
      notebook cell, metadata field, or commit message.
- [ ] I searched the upload for the sealed ids and paths with a
      pattern list that stays local and isn't itself uploaded. The
      queue 8 batch gate job is meant to automate this; until it's
      run and trusted, the search is manual and gets logged.
- [ ] There's no git history in the upload, or the history was checked
      commit by commit. A clean working tree doesn't mean a clean
      history.
- [ ] No dataset source, kernel source, or attached file pulls sealed
      material in from somewhere else.
- [ ] The destination is private, and I checked the actual setting
      instead of assuming the default.
- [ ] No secrets looking strings ride along. That's a separate risk,
      but the same upload is the chance to catch it.
- [ ] Trajectories, patches, and logs in the upload come from
      screening tasks only, and I checked the task ids inside them,
      not just the file names.
- [ ] I recorded what went up, where, and when, in a log that doesn't
      itself name sealed material.

## If sealed material leaks

1. Stop. Don't upload anything else until the leak is scoped.
2. Write down what leaked, where it went, who could have seen it, and
   when. Don't put the leaked content itself in the incident note if
   the note travels wider than the sealed set does.
3. Mark the affected tasks as exposed. An exposed task isn't quietly
   swapped or quietly kept. The owner decides, in writing, whether it
   stays in with a label, moves to screening, or leaves the set, and
   the sealed count in every later doc matches that decision.
4. Results get reported with the exposure stated. A pass on an exposed
   task doesn't count the same as a pass on a sealed one, and the
   report shouldn't average the difference away.

## When screening ends

Screening ends when the owner says the setup is frozen, not when a
batch happens to finish. At that point, and not before, sealed tasks
may go to a lane one at a time under the lane rules above. Any change
to the harness, prompt, model, limits, or scoring after the first
sealed task runs means the sealed run isn't one experiment anymore,
and that gets stated in the report instead of smoothed over.

## Sources and status

- OPENED: doc30.md, job 9, for the assignment.
- OPENED: ~/workspace/night-queue3/out/ONE_PAGE_STATUS.md, for the 20
  tasks, the 6 screening and 14 sealed split, and the hidden test rule.
- OPENED: ~/workspace/night-queue3/out/CONTAMINATION_CHECKLIST.md, for
  the private location with a recorded hash rule.
- OPENED: ~/workspace/night-queue5/out/RISK_REGISTER.md, items 3 and 5,
  for the egress and hidden test risks. Both stay UNVERIFIED there.
- NOT OPENED: the sealed set itself, on purpose. Nothing in this file
  rests on seeing it.
- UNVERIFIED: where the sealed set lives today, who has seen it, and
  whether egress is blocked or logged on any lane.
