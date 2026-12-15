# Process update: how Muse rounds are verified

What changed is simple. Tools don't get believed because their
tests pass anymore. They get run on real data, and the flags they
raise get checked against real trajectories.

The reason is concrete. A patch classifier passed its tests and
then misclassified real runs: an overflow ending with an empty
patch came out as a generic error, an overflow ending with a patch
looked like a normal result, and a missing trajectory file wasn't
reported as missing. The tests weren't wrong about the cases they
covered. They just never covered the endings real runs actually
produce, including a format-error ending that still left a patch
behind.

So verification now has two steps instead of one. First, the
usual one: code ships with tests, and the tests pass. Second, the
new one: the tool runs on real trajectories, and every class it
assigns gets compared against what the trajectory itself says,
starting with the recorded exit status. Where the tool and the
trajectory disagree, the tool is wrong until shown otherwise, and
the disagreement becomes a new test case with the real shape in
it.

The same standard now applies to claims, not just code. Batch
results get reported with their denominators, their failure
shapes, and their confounds attached, and a single batch gets
called a signal rather than proof. If a source can't be opened,
it's marked NOT OPENED and nothing rests on it.

Tests still matter. They just aren't the finish line anymore.
Real data is.
