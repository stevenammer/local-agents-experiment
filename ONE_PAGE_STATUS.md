# One-page status: the local agents experiment (Dec 14, evening)

## What we're trying to find out

the owner pays for two top-tier AI coding assistants, and their weekly allowance runs out. The idea: let the expensive assistant plan and review, and let a free or cheap model write most of the code. If it works, the same allowance should stretch about twice as far.

The bar was set in writing before the runs started, so it can't be moved later to make the results look good. The cheap route wins only if it uses at least half as much of the paid allowance per accepted change, while passing no more than 2 tasks fewer out of 14 than the expensive assistant working alone.

## How the test is set up

There are 20 small coding tasks from real public projects, each a real past fix turned back into a problem: tests fail before the fix, pass after it. Six are for practice. The other 14 are sealed and will be scored once, at the end, with the setup frozen, so nobody can tune to the final exam. The model writing code never sees the hidden tests that judge it, and a change only counts if they pass.

## What's been learned so far

The first surprise: an old score was measuring a broken setup, not a weak model. A small laptop model had scored 2 of 10, but most runs crashed or came back unreadable before any code ran. Check the ruler before blaming the model.

Early numbers are small and aren't a verdict yet. The expensive assistant alone passed 2 of 2 practice tasks. The small laptop model has passed 1 of 4 so far on an older set, and it's slow, roughly 20 to 60 minutes a task. A bigger free model running on borrowed graphics chips (free computer time from Kaggle) passed 1 task on its first full try, using none of the paid allowance, then passed 2 of 6 in its first batch. Two of those six ran out of working memory mid-task, and two handed in empty changes, which looks like a filing bug in our own setup rather than the model giving up. That cause is still UNVERIFIED.

Some savings are already real. Trimming the standing instructions cut session startup cost by about a third, and a tool that shrinks bulky machine-readable output cut one test session by about a third too. The hidden tests have rejected every deliberately useless change so far, empty and gutted code alike, 4 of 4. One cheat is still untried: hard-coding the answer for one known input.

## What's running now, and what's next

As of doc 24 (Dec 14 evening), two more free batches are running to see whether 2 of 6 repeats, a second free service (Colab) is rebuilding its software, and the laptop model works overnight. Next: score those batches, finish the expensive assistant's last 4 practice tasks, fix the empty-change and memory problems, try the hard-coded cheat, then freeze everything and run the sealed 14.

## The 3 biggest open risks

1. **The numbers are too small and too narrow to prove much.** Fifteen of the 20 tasks come from one of the owner's own projects. On 14 sealed tasks, one or two lucky or unlucky flips could decide the headline, and "we can't tell yet" may be the honest answer.
2. **A pass might not mean honest, correct work.** The tasks come from public projects and the free computers can reach the internet, so a model could in principle look up the original fix. The hidden tests also haven't yet been shown to catch every cheat. Either hole would poison the results.
3. **Saving allowance on paper may not save time in practice.** Most of the counted usage is cheap re-reading of saved text, so halving the count may not halve what the owner feels. The free lane also queues for hours and crashes on long tasks. If the owner spends the savings babysitting the free route, it hasn't saved anything.

## Sources

Read in full: local copies of docs 01, 02, 03, 04, 05, 06, 07, 10, 12, 15, and 16, plus the downloaded markdown docs 20, 23, and 24, and the queue 1 and 2 log (MUSE_LOG.md) and RISKS_AND_UNKNOWNS.md. Skimmed (headings and key lines only): docs 08, 09, the markdown versions of 05, 17, 18, and 19, and the Google-doc version of 18. NOT READ: docs 11 (job hunt, not part of this experiment), 13, 14, the Google-doc version of 19, and the queue documents 21 and 22 themselves; those last two are covered here only through their output logs, so treat anything resting on them as secondhand.
