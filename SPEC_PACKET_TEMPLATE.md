# Spec packet template (job 6)

UNTESTED and UNVERIFIED: this template hasn't been used on a real task
yet, and nothing here was measured. It's a fill-in form, not a config.
It follows `SPEC_QUALITY_CHECKLIST.md` from queue 7, which was read in
full before this was written. If this template and that checklist ever
disagree, the checklist wins and this file needs fixing.

## What this is for

A frontier model fills in one packet per task, and the small model gets
the finished packet alongside the task. The point is to find out how
much of the gap is the small model not knowing what to do, versus not
being able to do it. That only works if the packet removes ambiguity
without removing the work being measured. A packet that quietly does
the hard part doesn't test execution; it tests transcription, and it
makes every other arm look worse by comparison.

## How to use it

1. Set the rules once, before any packet is written, and hold them for
   every task: the word cap, the pointer level (subsystem, file, or
   function), and the section order below. Don't tune them per task,
   because mixing levels makes tasks incomparable with each other.
2. The writer works from the issue text and the visible repo only. The
   writer must not have seen the gold patch, the hidden tests, or any
   other arm's attempt or result on that task. If the writer has seen
   any of those, say so in Part B or hand the packet to someone who
   hasn't.
3. Fill in Part A (what the small model sees) and Part B (the writer's
   record, which the small model never sees). Don't skip a packet
   because the issue looks clear already; every task in the arm gets
   one, or the arm is biased toward tasks where a spec helps most.
4. Run every leak test in Part B. A test you can't run counts as not
   run, not as passed.
5. Freeze the packet before any spec-fed run starts. Hash it or pin it
   some other way, so "the spec" is one fixed artifact and can't drift
   toward whatever works.
6. Give the spec-fed arm the same repo access, step limit, token
   budget, and tools as the arm it's compared against. The packet is
   the only difference. Report the packet's length and the cost of
   writing it alongside the results, because a frontier-written spec
   isn't free help.

## Hard fails: if any of these is true, rewrite the packet from the top

- It contains code, pseudocode close enough to transliterate, or a
  diff, for any part of the actual change.
- It names the exact lines to change and what to change them to.
- It states the root cause when finding the root cause is the task.
  Restating the symptom is help; giving the diagnosis is the leak.
- It includes inputs, expected outputs, or edge-case values that come
  from the hidden tests instead of the issue text or the visible repo.
- It mentions anything the writer could only know from the gold patch,
  the hidden tests, or a previous attempt's outcome, including soft
  versions like "watch out for the empty case" when nothing visible
  suggests the empty case matters.
- It was edited after seeing any arm's attempt or result on that task.

A failed packet gets rewritten and rechecked from the top, not patched
at the flagged sentence, because a leak usually means the writer's
whole framing came from the answer.

---

## Part A: the packet the small model sees

Copy everything between the two marker lines, fill in every field, and
delete the guidance in brackets. Keep the sections in this order for
every task. If a field doesn't apply, write "none" and say why in Part
B; don't delete the section, because format differences are a quiet way
for extra help to sneak into some packets and not others.

----- BEGIN PACKET (copy from here) -----

### Behavior wanted

[Plain words: what behavior should change, for whom, and what should
stay the same. Be generous here; this is the main help a spec is
allowed to give. State the symptom and the wanted behavior, not the
diagnosis and not the fix.]

### Acceptance criteria

[Behavior, not implementation: "a request with X returns Y", never "add
a check in function F". Only criteria the model could in principle
derive from the issue. Criteria copied from hidden tests aren't fair,
even reworded.]

- ...
- ...

### Where to look

[Pointers at the agreed pointer level only, the same level for every
task. Naming a subsystem or a directory is orientation. Naming the one
file is a strong hint; naming the function is stronger still; naming
the line is over the line unless the issue itself names it. List the
layers that exist if that helps orientation, but don't rank or
eliminate hypotheses, because "the bug is probably in the caching
layer" is diagnosis.]

### Files to touch and files that are off limits

[Only what follows from the issue or the visible repo, at the agreed
pointer level. Negative guidance like "don't change the parser" is
allowed only when the issue or the repo supports it. Negative guidance
that comes from knowing where the gold patch didn't go is a leak
wearing a helpful face, because it narrows the search space using
answer knowledge.]

- May touch: ...
- Must not change: ...

### Signatures and names to use

[Only names, signatures, constants, and strings that already appear in
the issue or in code the model can read, including public API
signatures that must not change. A new helper name, a new flag name, or
a magic constant is either invented, which makes a design decision for
the model, or copied from the answer, which is a leak. Naming an
existing helper to call is fine; writing the new logic isn't.]

- ...

### Edge cases to think about

[Categories a careful engineer would list from the issue alone, such
as empty input, duplicates, or boundary values. Never the specific
values any test uses. If a category is only guessable from the tests,
it doesn't go in.]

- ...

### Constraints and conventions

[Only constraints visible in the repo or stated in the issue: existing
conventions, stated performance limits, compatibility promises. You're
saving the model from rediscovering stated rules, not handing it
unstated ones.]

- ...

----- END PACKET (copy to here) -----

## Part B: writer's record (the small model never sees this)

Fill this in for every packet and keep it with the frozen packet. The
"what NOT to reveal" field lives here on purpose: if it went in Part
A, the list of things not to reveal would itself reveal them.

### What NOT to reveal, and confirmation that it wasn't revealed

[Name the categories you held back, in general terms: the root cause
if finding it is the task, any code or diff for the change, exact
lines to change, hidden-test inputs or expected values, anything
learned from the gold patch or from another arm's result, and any
identifier that doesn't appear in the issue or the visible repo. Don't
write the actual withheld content here if this record could ever be
shown to the model; categories are enough.]

- Held back: ...
- I confirm none of it appears in Part A, including reworded: [yes or
  no; if no, the packet fails and gets rewritten]

### Provenance

[For every concrete claim in Part A, point to where it came from: the
issue text, or a visible file. Any claim whose source is "I know how
this turns out" fails, however it's phrased.]

- Claim: ... Source: ...

### Fairness record

- Writer: ...
- What the writer had seen: [issue and visible repo only, or say
  exactly what else]
- What the writer had not seen: [gold patch, hidden tests, other
  arms' attempts or results, or say which of these doesn't hold]
- Pointer level used: [subsystem, file, or function; must match the
  level set for every task]
- Word cap set in advance: ... Actual length of Part A: ...
- Frozen how and when: [hash or other pin, and date]
- Spec-writing cost: [in whatever unit the other arms report]
- Borderline sentences kept or cut, and why: [if two reasonable people
  would disagree about whether a sentence leaks, write the disagreement
  down; the safer reading, cutting the sentence, is the default]

### Leak tests (all six, run on the finished packet)

- [ ] Spec-only test: could a competent person write the patch from
  Part A alone, without opening the repo? If yes, it leaks. A fair
  packet should be useless without the code.
- [ ] Subtraction test: delete Part A's most specific sentence. If the
  task gets dramatically harder, that sentence was carrying the answer.
- [ ] Provenance test: every concrete claim above points at the issue
  text or a visible file.
- [ ] Fresh-eyes test: someone who hasn't seen the gold patch or the
  tests read Part A and the issue and flagged anything that feels like
  it knows more than the issue does. The writer can't run this test on
  their own packet. Reader: ...
- [ ] Identifier sweep: every name, constant, and string in Part A
  exists in the issue or the visible repo. Anything unmatched was cut
  or is justified in writing above.
- [ ] Symmetry test: would this packet still look fair if the model
  passed instantly? If a fast pass would make you suspect the packet
  gave it away, it's too strong.

### Verdict

Pass means no hard fails, every field above either satisfied or waived
in writing with a reason, all six leak tests run and clean, and the
fairness record filled in. A passing packet is fair to run; it isn't
guaranteed leak-free, because the checklist lowers the risk and doesn't
prove a negative.

- Verdict: [pass or fail]
- Waivers, with reasons: ...

---

## Worked example on an invented toy task

Everything in this section is invented: the toy repo, the issue, the
file names, and the function names don't come from any real task, and
there are no real task ids here. It's here to show the shape of a
filled packet, not to show a solution, so it deliberately stops before
any fix.

Invented issue, in full: "The reading-room sign-up sheet lets the same
person book the same seat twice for the same hour. Booking a seat
that's already taken for that hour should be refused with a clear
message, and the existing booking should be left alone."

Filled Part A for that invented issue:

### Behavior wanted

When someone tries to book a seat for an hour that already has a
booking for that seat, the booking shouldn't go through, and the
person should get a clear message saying the seat is taken for that
hour. Bookings for a free seat, or for the same seat at a different
hour, should keep working the way they do now. Existing bookings
shouldn't be changed or removed by a refused attempt.

### Acceptance criteria

- Booking a seat for an hour when that seat is free for that hour
  succeeds, as it does now.
- Booking a seat for an hour when that seat already has a booking for
  that hour is refused, with a message that says the seat is taken.
- A refused booking leaves the existing booking exactly as it was.
- Booking the same seat for a different hour still succeeds.

### Where to look

The booking flow lives in the invented `signups` package. It has a part
that takes booking requests and a part that stores bookings; both are
worth reading before changing anything.

### Files to touch and files that are off limits

- May touch: files in the invented `signups` package.
- Must not change: the invented message wording for successful
  bookings, because the issue doesn't ask for that to change.

### Signatures and names to use

- `book_seat(seat, hour, name)`, an invented existing entry point;
  don't change its signature, because callers already use it.

### Edge cases to think about

- The same person booking the same seat and hour twice.
- Two different people booking the same seat and hour.
- The same seat booked for back-to-back hours.

### Constraints and conventions

- Keep the change inside the booking flow; the issue doesn't ask for
  any change to how bookings are displayed.

Filled Part B notes for that invented example, shortened:

- Held back: why the duplicate booking gets through today, where in
  the code that happens, and any code for refusing it. I confirm none
  of that appears in Part A, including reworded.
- Provenance: every behavior claim above restates the invented issue;
  `book_seat(seat, hour, name)` and the `signups` package are invented
  stand-ins for names a real writer would copy from the visible repo.
- Pointer level used: subsystem (the package), which is the level this
  example assumes was set for every task.
- Leak tests, as they'd be recorded: the packet can't be turned into a
  patch without opening the repo, because it never says where bookings
  are checked or stored; deleting its most specific sentence, the
  acceptance criterion about refused bookings, removes a requirement
  but doesn't remove a solution, because no solution is in there.
- Verdict for the example: shape only. It isn't a real packet, it
  wasn't frozen, and no fresh-eyes reader has seen it, so by the rules
  above it wouldn't count as passed if it were real.

One thing the example is meant to show: it never says what's wrong in
the code. If the invented issue's difficulty were finding why
duplicates slip through, saying why would be the leak, and the packet
would fail even though every sentence in it was true.
