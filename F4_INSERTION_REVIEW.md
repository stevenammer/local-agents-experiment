# F4 insertion routine review (queue 12, job 20)

## What's opened and what isn't

The routine's actual source is NOT OPENED. It isn't in doc 36,
and a search of the local workspace for `mini_f4` and for the
anchor text found config files that contain the anchor, but no
insertion code. So this review is of the specification, not of
an implementation. Every failure below is a way an
implementation that matches the spec as written could still go
wrong. Which ones are real depends on code nobody here has
read, and that's UNTESTED until the source is in hand.

What the spec says (doc 36, job 20): the routine reads
mini.yaml from the installed package, requires the anchor
`## Command Execution Rules` exactly once, takes that line's
indentation, inserts the F4 block indented the same before it,
and writes `/tmp/mini_f4.yaml`; both mini calls use that file.

Local context, OPENED: in the queue 7 baseline config and the
queue 9 F4 config, the anchor sits indented by four spaces
inside what looks like a block scalar (the system prompt), and
in the queue 9 file the F4 text already sits right before the
anchor. So the intended insertion point is inside prompt text,
not at mapping level. That matters: most of the YAML breakage
below comes from the insertion landing somewhere that isn't
prompt text, or from prompt text that stops being prompt text
because a line dedents out of the scalar.

Track B is building `fake_mini_yaml_patch_test.py` plus tests
from the same spec in parallel. The last section names the
tests that must exist so coverage can be checked against this
list. A test name here is a requirement, not a claim that the
test exists yet.

## Ways it could silently insert nothing

1. The count check passes but the insert doesn't happen. If the
   count is done with a substring search and the insert with a
   line-anchored regex (or the reverse), the two can disagree:
   the anchor exists once as a substring inside a longer line,
   the regex matches no line, nothing is inserted, and the
   output file is a clean copy of the input. Both mini calls
   then run the unmodified config and the arm reads as "F4 did
   nothing" instead of "F4 never ran".
2. The anchor line has trailing spaces or a trailing tab. A
   count on the bare anchor text finds one; an insert anchored
   on end-of-line finds none. Same silent no-op.
3. CRLF line endings. If the file is read in binary or with
   newline translation off, the anchor line ends with a carriage
   return. Depending on how the match is written, the count
   finds one and the insert finds none, or the indent capture
   swallows the carriage return.
4. The anchor is the last line and the file has no trailing
   newline. Line-splitting code that expects a terminator can
   drop or skip the final line.
5. The write fails and the failure is swallowed, or the caller
   doesn't check the return. `/tmp/mini_f4.yaml` from a prior
   run is still sitting there, so both mini calls happily use a
   stale config. This is the worst version: the run looks
   configured and isn't. A stale file can also carry an older
   F4 wording, so the arm isn't even the arm that was declared.
6. The routine succeeds but one of the two mini calls doesn't
   actually use the file: a later flag overrides the config
   path, an environment variable wins, the path is relative and
   the working directory differs between calls, or one call
   runs in a container where `/tmp` is a different filesystem.
   The spec says both calls use that file; nothing in the spec
   verifies it.
7. Version drift in the installed package: a newer mini.yaml
   renames the heading ("Command execution rules", different
   case, a non-breaking space, a zero-width character). The
   count is then zero. If zero is an error, that's loud and
   fine. If there's any fallback to the unmodified config, it's
   a silent no-op arm. The spec doesn't say what zero does.
8. The read resolves to the wrong mini.yaml: an editable
   install, two installs on the path, a zipimport where
   `__file__` doesn't point at a real file, or package data
   missing from the wheel so a fallback path is used. The
   routine then patches a config the mini calls never load, or
   loads one with no anchor and falls back.
9. Encoding: a UTF-8 BOM at the top of the file, or non-UTF-8
   bytes elsewhere in the prompt. A strict decode can raise
   (loud, fine) or a lossy decode can mangle text and shift
   what the anchor search sees. Reading with the locale encoding
   instead of UTF-8 makes this machine-dependent.

## Ways it could insert twice, or in the wrong place

10. The anchor appears in a comment, a quoted string, an
    example prompt inside another value, or documentation text,
    and the real heading is formatted slightly differently. The
    count is exactly one, so the guard passes, and the block
    lands in the comment or the example. Inserted into a
    comment it's inert; inserted into a quoted string it can
    break the string or change a different prompt.
11. The F4 block itself contains the anchor text, or a line
    that contains it. Then a second run of the routine on its
    own output counts two anchors and either errors (loud) or,
    if the count check runs before insertion on the original
    only, inserts again. Idempotency isn't in the spec.
12. The routine runs twice in one launch (once per mini call,
    say), and the second run reads `/tmp/mini_f4.yaml` instead
    of the package file, or reads the package file but appends
    to the output. Either way the prompt carries the block
    twice, which is a different arm from the one declared.
13. Two launches run at once and share the fixed `/tmp` path.
    One overwrites the file while the other is starting its
    mini calls, so a run can pick up another run's config
    mid-flight. The fixed name makes this a when, not an if,
    once runs overlap.
14. The anchor count is checked on text that includes the F4
    block template, or the check runs after insertion. Both
    reorderings change what "exactly once" means and can pass a
    file that already had the block.
15. Indentation is taken from the anchor line, but the anchor
    line is indented deeper than the block scalar's content
    (a nested example, a list continuation). The block then
    lands at the wrong depth: still inside the scalar, but as
    preformatted text, or outside it entirely (see below).
16. "Inserts the F4 block indented the same" is ambiguous for
    lines of the block that are already indented (a list, a
    code fence, a quoted command). Prepending the anchor indent
    to every line double-indents those lines; normalizing the
    block first doesn't. The two readings produce different
    prompt text, and only one is intended. Blank lines inside
    the block are part of this: a blank line written with
    trailing indent spaces inside a literal block is spaces in
    the prompt, and a truly empty blank line is fine in YAML
    but some strict re-emitters treat it differently.
17. The block doesn't end with a newline, so the anchor line is
    glued onto the block's last line. The anchor text is still
    present once, the count still passes on a re-read, and the
    heading is gone as a heading.
18. The block starts or ends with a blank line, changing the
    paragraph structure of the prompt. Not a crash, but the
    arm's prompt differs from the declared text in a way a
    diff of top-level keys won't show.

## Ways it could break the YAML, or change its meaning

19. A line of the F4 block dedents below the scalar's
    indentation. In a block scalar, the first line less
    indented than the content ends the scalar. That line and
    everything after it is then parsed as YAML structure: a
    line like `Note: do X` becomes a mapping key, a line
    starting with `- ` becomes a sequence entry, and a plain
    sentence is a parse error. This is the single most likely
    break, because prompt text naturally contains lines that
    start at column zero in the source template.
20. The scalar has an explicit indentation indicator (for
    example `|4`) or a chomping indicator (`|-`, `|+`), and the
    anchor's indentation doesn't match the indicator. Taking
    the anchor's indent as truth then inserts at a depth the
    parser reads differently from the surrounding lines.
21. Tabs. YAML forbids tabs for indentation. If the anchor
    line is tab-indented (inside a literal block that's legal
    content, since the scalar's indent is spaces and the tab is
    part of the text), copying that indent onto the block puts
    tabs where the parser may read them as structure. A tab
    inside the F4 block's own lines has the same problem at
    the dedent boundary.
22. The insertion lands at mapping level instead of inside the
    scalar (anchor in a comment near the top, say), and the F4
    block contains a key that already exists. Most YAML
    loaders take the last duplicate key silently, so the config
    parses, one value quietly wins, and a check that only one
    top-level key differs can still pass while the effective
    config is wrong.
23. Anchors, aliases, and merge keys elsewhere in the file: if
    the prompt value is shared through an alias, editing the
    text edits every user of that value, or the inserted text
    lands in a value that another key inherits. A top-level key
    diff won't see it.
24. The output parses but the prompt template breaks at render
    time: the F4 block contains braces, a percent sign, or
    template syntax that the harness formats. That's not a
    YAML failure, so a parse check passes and the run dies
    later, or worse, renders with a substitution nobody
    declared.
25. Partial write: the process is killed, the disk fills, or
    the machine loses power mid-write, and the file is left
    truncated. Writing in place truncates first, so even a
    failed write destroys the previous good file. A mini call
    that starts during the write reads half a config. There's
    no atomic rename, no fsync, and no re-read check in the
    spec.
26. A pre-planted symlink at `/tmp/mini_f4.yaml` pointing
    somewhere else. A plain open-for-write follows it and
    overwrites the target with config text. A FIFO at that
    path hangs the write. A directory there errors, which is
    loud, but only if the error isn't swallowed (item 5).
27. The copied config may carry secrets or endpoints from the
    installed mini.yaml, and `/tmp` with a default umask is
    world-readable. The spec doesn't mention permissions or
    cleanup, so the copy can outlive the run.
28. Line-ending conversion on write: reading with universal
    newlines and writing back converts every CRLF in the file
    to LF. Inside a literal block that changes the prompt
    text; everywhere else it's harmless. The diff then shows
    the whole file changed, which hides the one change that
    matters.
29. The source file changes between the read and the mini
    calls (package upgraded mid-launch), or the two calls load
    different package versions. Nothing pins a hash or version
    of what was patched, so the run can't prove afterwards
    which config it used.

## What a hardened version would do

Not implemented here; this is the bar the tests should hold
the routine to.

- Fail loud on zero or multiple anchors, on any read or write
  error, and on a missing output file. No fallback to the
  unmodified config, ever. A failed insertion is a failed arm,
  not a control arm.
- Match the anchor as a whole line, with the count and the
  insert using the same matcher, and say in the error what was
  found (count, and the near-miss lines).
- Write to a unique temporary file in the same directory,
  fsync, then rename over the target. Refuse to follow a
  pre-existing symlink at the target. Set restrictive
  permissions.
- Re-read the written file and verify: it parses as YAML, the
  anchor appears exactly once, the F4 block appears exactly
  once, and the parsed config differs from the parsed source
  only in the intended prompt value. The top-level key check
  from job 8 is necessary but not sufficient; the prompt text
  itself has to diff as declared, and duplicate keys have to
  be rejected rather than last-wins.
- Make it idempotent: running it on its own output either
  refuses or produces the identical file, never a second copy
  of the block.
- Log the source path, the package version if available, and
  a hash of both files, so a finished run can prove which
  config it used.
- Verify both mini calls resolve to the written file, not just
  that the path was passed.

## Tests that must exist

Names are for the coordinator to check track B's coverage.
Each maps to the items above.

Happy path and guard rails:

- `test_anchor_once_inserts_block_before_anchor` (spec)
- `test_only_intended_prompt_value_differs` (items 18, 22, 23)
- `test_anchor_missing_fails_loud` (item 7)
- `test_anchor_twice_fails_loud` (spec)
- `test_anchor_case_variant_is_missing` (item 7)
- `test_no_output_file_left_on_failure` (items 5, 25)

Silent no-op traps:

- `test_anchor_inside_longer_line_is_not_a_match` (item 1)
- `test_anchor_trailing_spaces` (item 2)
- `test_anchor_crlf_file` (items 3, 28)
- `test_anchor_last_line_no_trailing_newline` (item 4)
- `test_stale_output_not_used_after_failed_insert` (item 5)
- `test_bom_and_non_utf8_input` (item 9)

Wrong place and double insert:

- `test_anchor_in_comment_is_not_the_heading` (item 10)
- `test_anchor_in_quoted_string_is_not_the_heading` (item 10)
- `test_block_containing_anchor_text` (item 11)
- `test_second_run_is_idempotent_or_refuses` (items 11, 12)
- `test_concurrent_writes_do_not_share_a_path` (item 13)
- `test_anchor_deeper_than_scalar_content` (item 15)
- `test_preindented_block_lines_not_double_indented` (item 16)
- `test_blank_lines_in_block` (item 16)
- `test_block_without_trailing_newline` (item 17)

YAML breakage:

- `test_dedented_block_line_rejected_or_reindented` (item 19)
- `test_explicit_indentation_indicator` (item 20)
- `test_chomping_indicator_preserved` (item 20)
- `test_tab_indented_anchor` (item 21)
- `test_tabs_inside_block` (item 21)
- `test_duplicate_key_rejected` (item 22)
- `test_aliased_prompt_value` (item 23)
- `test_template_braces_in_block` (item 24)
- `test_output_parses_and_round_trips` (items 19 to 23)

Write safety:

- `test_partial_write_leaves_no_truncated_config` (item 25)
- `test_symlink_target_not_followed` (item 26)
- `test_output_permissions_restrictive` (item 27)
- `test_source_and_output_hashes_logged` (item 29)

Some of these need the real routine, not a stand-in, and are
UNTESTED until its source is opened. The fake-config tests
from job 8 can cover the text-level ones (anchor matching,
indentation, idempotency, dedent) against a stand-in that
follows the spec; the write-safety and both-calls checks only
mean anything against the real launch path.

## Flags

- The routine's source is NOT OPENED, so this review can't say
  which items are live bugs. It says what the spec leaves open.
- The installed package's mini.yaml is NOT OPENED either; the
  four-space anchor indent comes from local config copies,
  which may not match the installed version. That's item 29 in
  miniature.
- n=6 is screening. If an F4 run silently ran the unmodified
  config, six tasks can't distinguish that from a real null
  result after the fact. The verification has to happen at
  launch, not in the readout.
