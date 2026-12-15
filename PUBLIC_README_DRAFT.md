# Can a free model do the coding while a paid assistant plans?

This repo tests a simple idea. A paid AI assistant plans, reviews, and scores. A free or cheap model, running on free graphics hardware or a laptop, writes most of the code. If that works, the paid allowance stretches further. It hasn't been shown to work yet. That's what the experiment is for.

There are 20 small coding tasks, each built from a real past fix. Six are for practice and setup. Fourteen are meant to stay sealed until the setup is frozen, then get scored once. The coding model isn't given the hidden tests that judge it. The bar was written down before the runs: at most half the paid allowance per accepted change, and no more than 2 tasks fewer passed out of 14. "Can't tell" is an allowed answer, and it may be the honest one.

## What's measured so far

These numbers come from local status notes, not from a fresh check of the repo, so treat them as reported and UNVERIFIED here. The paid assistant passed 2 of 2 practice tasks. A bigger free model passed 2 of 6 in its first batch. Two runs ran out of context room and two handed in empty changes. A small laptop model passed 1 of 4 on an older set and was slow. Hidden tests rejected the deliberately useless changes tried so far, 4 of 4, but other cheats haven't been tried. Later batches reportedly hit context overflow often, and twice a run submitted cleanly with an empty patch, apparently because the failing tests named in the task weren't in the working tree. That cause is UNVERIFIED.

## How to run the tools

The tools are small Python 3 scripts using only the standard library. They read run records, called trajectories, and patches, and they print findings. They don't call any model. Examples, from the copies on disk:

    python3 patch_sanity.py change.patch
    python3 egress_check.py run.traj.json
    ./run_all_tests.sh

Each tool has a matching test file. Some trajectory field names are modeled, not checked against a real capture, and those tools say so.

## Honest limits

Fourteen sealed tasks can't prove a pass rate difference. Most tasks come from a small set of projects, so results may not generalize. Free lanes can reach the internet, so a pass isn't automatically honest. Planning, scoring, and babysitting time count against the savings, and they haven't been fully counted yet. Nothing here is a product. It's a measurement in progress.

Opened for this draft: local docs 25 to 31, the one page status v2, the tools index, and a few tool files. The repo itself wasn't accessible, and no repo file was opened.
