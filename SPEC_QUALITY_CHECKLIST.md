# Spec quality checklist (job 15)

Reasoning only. No task ids, no citations, nothing here was measured. This is
a checklist to run on each frontier-written spec packet before the spec-fed
control arm uses it, so that arm measures what it's supposed to measure.

## What the spec-fed control is for, and what would ruin it

The control exists to answer: how much of the gap is the small model not
knowing what to do, versus not being able to do it? You hand it a good spec
and see if it can execute. That reading only holds if the spec helps the way
a good human handoff helps: it clarifies the goal, the constraints, and what
done looks like, and the model still has to find the code, work out the
change, and write it.

A spec leaks when it quietly does the hard part of the task for the model.
Then a pass doesn't show the model can execute a spec; it shows the model can
transcribe one. Worse, a leak inflates the control arm and makes every other
arm look worse by comparison, so the damage isn't confined to one number.

The working line: a spec may remove ambiguity, but it may not remove the
work being measured. If the task's difficulty is figuring out what's wrong,
the spec can't say what's wrong. If the difficulty is writing the fix once
the problem is clear, the spec can describe the problem fully and must stop
before the fix.

## Hard fails (any one of these kills the packet, rewrite it)

- [ ] The spec contains code, pseudocode close enough to transliterate, or a
  diff, for any part of the actual change. Naming an existing helper to call
  is fine; writing the new logic isn't.
- [ ] The spec names the exact lines to change and what to change them to.
  Either half alone can be borderline; both together are the answer.
- [ ] The spec states the root cause when finding the root cause is the
  task. Restating the symptom is help; giving the diagnosis is the leak.
- [ ] The spec includes inputs, expected outputs, or edge-case values that
  come from the hidden tests rather than from the issue text or the visible
  repo. If a value couldn't be derived without the tests, it can't be in
  the spec.
- [ ] The spec mentions anything the writer could only know from the gold
  patch, the hidden tests, or a previous attempt's outcome. This includes
  soft versions: "watch out for the empty case" is a leak if the only
  reason to say it is that a hidden test checks the empty case and nothing
  visible suggests it.
- [ ] The spec was edited after seeing any arm's attempt or result on that
  task. A spec tuned against failures is training on the test, even if each
  edit looks innocent.

## Content checks (what a fair spec may and may not carry)

- [ ] Goal restated in plain words: what behavior should change, for whom,
  and what should stay the same. This is the main help a spec is allowed to
  give, so it should be generous here.
- [ ] Acceptance criteria stated as behavior ("a request with X returns Y"),
  not as implementation ("add a check in function F"). Behavior criteria
  the model could in principle derive from the issue are fair; criteria
  copied from hidden tests aren't, even reworded.
- [ ] Constraints that are visible in the repo are fair game: public API
  signatures that must not change, existing conventions, files that are off
  limits, performance limits stated in the issue. The spec is saving the
  model from rediscovering stated rules, not handing it unstated ones.
- [ ] Pointers to where to look are rationed. Naming a subsystem or a
  directory is orientation. Naming the one file is a strong hint and should
  be a deliberate, recorded choice, the same choice for every task. Naming
  the function is stronger still. Naming the line is over the line unless
  the issue itself names it. Whatever level you pick, pick it once, write it
  down, and hold it for all packets, because mixing levels makes tasks
  incomparable with each other.
- [ ] Edge cases are described as categories a careful engineer would list
  from the issue alone (empty input, duplicates, boundary values), never as
  the specific values the tests use. If the category itself is only
  guessable from the tests, it doesn't go in.
- [ ] Negative guidance ("don't change the parser") is allowed only when it
  follows from the issue or the repo. Negative guidance derived from knowing
  where the gold patch didn't go is a leak wearing a helpful face, because
  it narrows the search space using answer knowledge.
- [ ] No identifiers appear in the spec that don't appear in the issue or in
  code the model can read. A new helper name, a new flag name, a magic
  constant: each one is either invented (and then it's a design decision
  the spec is making for the model) or copied from the answer (and then
  it's a leak). Both are unfair, in different directions.
- [ ] The spec doesn't rank or eliminate hypotheses. "The bug is probably in
  the caching layer" is diagnosis. Listing the layers that exist is
  orientation. Keep to orientation.

## Leak tests (run these on the finished packet)

- [ ] Spec-only test: could a competent person write the patch from the spec
  alone, without opening the repo? If yes, it leaks. A fair spec should be
  useless without the code, because the code is where the work is.
- [ ] Subtraction test: delete the spec's most specific sentence. If the
  task gets dramatically harder, that sentence was carrying the answer, not
  removing ambiguity. Fair spec sentences each remove a little confusion;
  none of them is load-bearing for the solution.
- [ ] Provenance test: for every concrete claim in the spec, the writer can
  point to where it came from: the issue text, or a visible file. Any claim
  whose source is "I know how this turns out" fails, however it's phrased.
- [ ] Fresh-eyes test: someone who hasn't seen the gold patch or the tests
  reads the spec and the issue, and flags anything in the spec that feels
  like it knows more than the issue does. The writer can't run this test on
  their own packet; knowing the answer makes leaks invisible to the person
  who wrote them.
- [ ] Identifier sweep: search the spec for names, constants, and strings,
  and check each one exists in the issue or the visible repo. Anything
  unmatched gets cut or justified in writing.
- [ ] Symmetry test: would this spec still look fair if the model passed
  instantly? If a fast pass would make you suspect the spec gave it away,
  the spec is too strong, and it's cheaper to fix now than to argue about
  the result later.

## Fairness controls (so the arm compares cleanly)

- [ ] Same information budget for every packet: a word or token cap, set in
  advance, roughly the same for all tasks. A spec that's three times longer
  on one task is three times more help, and the arm stops being one arm.
  Report the actual length of each packet alongside results.
- [ ] Same pointer level for every packet (subsystem, file, or function, per
  the content checks above). Record the level chosen.
- [ ] The spec writer works from the issue and the visible repo only, blind
  to the gold patch, the hidden tests, and other arms' results. If the
  writer has seen any of those for a task, that packet is marked as such or
  rewritten by someone who hasn't. Frontier model or human, same rule.
- [ ] Packets are frozen before any spec-fed run starts, and frozen means
  hashed or otherwise pinned, so "the spec" is one fixed artifact, not a
  moving target that drifts toward whatever works.
- [ ] The spec-fed arm gets the same repo access, step limit, token budget,
  and tools as the arm it's compared against. The spec is the only
  difference; if the spec also buys extra steps, you've changed two things.
- [ ] The cost of writing the spec is counted or at least reported. A
  frontier-written spec isn't free help, and a control that hides its own
  cost will make the small model look cheaper than the pipeline really is.
  Report spec-writing tokens separately if they can't go in the same ledger.
- [ ] Every task in the arm gets a packet, including ones where the writer
  found the issue already clear. Skipping clear tasks, or writing thin
  packets for them, biases the arm toward tasks where a spec helps most.
- [ ] The packet format is identical across tasks: same sections, same
  order. Format differences are a quiet way for extra help to sneak into
  some packets and not others.

## Pass and fail criteria for a packet

Pass: no hard fails, every content check either satisfied or waived in
writing with a reason, all six leak tests run and clean, and the fairness
controls (length, pointer level, writer blindness, freeze) recorded for the
packet. A packet that passes is fair to run, not guaranteed leak-free; the
checklist lowers the risk, it doesn't prove a negative.

Fail: any hard fail, any leak test that can't be run (no fresh-eyes reader
available counts as not run, not as passed), or a packet whose provenance
can't be stated. A failed packet gets rewritten and rechecked from the top,
not patched at the flagged sentence, because a leak usually means the
writer's whole framing came from the answer.

Borderline calls get written down with the packet, not resolved silently.
If two reasonable people would disagree about whether a sentence leaks, the
disagreement itself is information the results reader deserves, and the
safer reading (cut the sentence) is the default, since a slightly thin spec
costs a little signal while a leaking spec costs the arm's meaning.

## Record to keep per packet

- [ ] Writer, and what the writer had and hadn't seen.
- [ ] Length in words or tokens, pointer level used, freeze hash or date.
- [ ] Leak tests run, by whom, and any borderline sentences kept or cut.
- [ ] Spec-writing cost, in whatever unit the other arms report.
