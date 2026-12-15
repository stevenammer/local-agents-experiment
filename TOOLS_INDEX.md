# Tools index (job 11)

**Read this first:** I don't have access to the public repo from here, so this
index is built from the copies on disk, not from the repo. It may miss
repo-only tools, and two are already visible by reference: `route_log.py`
(named in report_by_repo.py's docstring as the writer of routes.csv) and
`meter.py` version 1 (named in meter_v2.py's docstring) aren't in any
directory I opened. Treat this as "every tool found on disk," not "every tool
in the repo."

OPENED (listed, and every tool file's docstring head read):
`~/workspace/night-queue/out`, `night-queue2/out`, `night-queue3/out`,
`night-queue4/out`, `night-queue5/out`, `night-queue6/out`,
`night-queue7/out` (queue 7's own tools were added in a follow-up pass by
the queue 7 coordinator once they landed, with test counts from suites
actually run: 23 + 33 = 56 tests, all passing Dec 14, 2026),
`round12/out`, `round13/out`. NOT OPENED: the public repo
itself (no access), and the .md notes beyond their filenames.

Test counts are counted, not run: I counted `def test` lines in each tool's
matching `test_*.py` with grep. I didn't run any suite for this index, so
every count below is unverified as a pass claim. It only says how many test
methods exist. Duplicates are deduped to one line, with the latest location
named. The grouping is my own call, by when in the loop you'd reach for the
tool; a few tools straddle groups and I put each in its main one.

22 tools found (19 from queues 1 to 6 and rounds 12 to 13, plus 3 new in queue 7).

## Before a run (setup, contamination guards, planning)

- `task_ledger.py` (round13/out) - library, no CLI: keeps each commit in at
  most one named set (screening, sealed, dev, training, and friends) and
  raises on overlap. In: commit-to-set mapping, JSON file via load/save.
  Out: ledger object, saved JSON, disjointness and cutoff counts. Tests: 25.
- `firewall_check.py` (night-queue/out) - library, no CLI: flags training
  candidate hunks that look like hidden task material, by normalized token
  overlap, shared symbol names, and shared commit-message phrases. In: lists
  of candidate and task hunks (dicts or plain code strings) plus thresholds.
  Out: flagged pairs for a human to inspect; a flag isn't proof of leakage.
  Tests: 14.
- `degenerate_patches.py` (latest copy night-queue3/out, byte-identical to
  night-queue2/out; its test file lives in night-queue2/out) - library, no
  CLI: writes three deliberately bad patches (empty, stubbed bodies,
  hard-coded special case) to check a hidden-test vault rejects them. In:
  source dir, target files, function name, one input/output pair. Out: three
  .patch files and their paths. Tests: 22.
- `power_table.py` (night-queue6/out) - prints how much disagreement a small
  paired run can afford under the win margin, and the smallest difference an
  exact sign test could detect. In: optional --n, --margin, --alpha. Out:
  text table. Tests: 13.

## During and right after a run (trajectory, patch, and receipt checks)

- `TRAJECTORY_ANALYZER.py` (night-queue4/out, uppercase name as found) -
  analyzes one mini-swe-agent trajectory: per-message sizes, largest
  observations, cumulative characters, whether git commit ran. In: a
  .traj.json path, optional --top and --json. Out: text or JSON report. Its
  own docstring marks the trajectory field shapes UNVERIFIED. Tests: 14.
- `traj_tokens.py` (night-queue5/out) - sums prompt and completion tokens per
  assistant step from a trajectory, and says plainly when usage is partial or
  absent instead of printing zeros. In: trajectory JSON files, optional
  --json. Out: per-step and total token counts. Usage field names UNVERIFIED
  per its docstring. Tests: 7.
- `egress_check.py` (night-queue6/out) - scans a trajectory for network
  egress commands (curl, git fetch, Python network calls, URLs) to test
  whether a worker could have fetched upstream code. In: .traj.json files,
  optional --json. Out: hit list with step numbers; exit 0 clean, 1 hits,
  2 unreadable. Action shape UNVERIFIED per its docstring. Tests: 25.
- `traj_diff.py` (night-queue6/out) - compares two trajectories of the same
  task: step counts, files edited, first divergent command, final patch
  overlap. In: two .traj.json paths, optional --json and
  --fail-on-divergence. Out: text or JSON comparison. Final patch location
  UNVERIFIED per its docstring. Tests: 20.
- `patch_sanity.py` (night-queue5/out) - sanity-checks a unified diff before
  scoring: empty, malformed, touches test files, too many files, binary,
  huge hunks. It doesn't try to apply the patch. In: patch files, optional
  --max-files, --max-hunk-lines, --json. Out: one finding per line; exit 1
  on any finding. Tests: 10.
- `planted_edit_check.py` (night-queue6/out) - checks whether a planted
  known edit shows up in the patch a lane returned (present, partial,
  absent, or cannot_tell). In: base tree dir, planted patch or tree,
  returned patch. Out: verdict, with missing lines listed; exit code carries
  the verdict. Tests: 12.
- `validate_receipt.py` (night-queue5/out) - checks canary receipt JSON for
  missing or odd fields, split into errors and warnings. In: receipt JSON
  files, optional --json. Out: findings; exit 1 on any error. Receipt shape
  UNVERIFIED per its docstring. Tests: 9.
- `batch_summary.py` (night-queue5/out) - summarizes many canary receipts as
  one markdown table (lane, build mode, minutes, tasks, vault passes). In:
  receipt JSON files or a directory of them. Out: markdown table; missing
  values show as "-", never as made-up zeros. Receipt shape UNVERIFIED per
  its docstring. Tests: 6.

## Scoring and reporting

- `compare_runs.py` (night-queue5/out) - compares two paired result tables
  task by task: agreement, discordant pairs, exact two-sided sign test. In:
  two CSV, TSV, or JSON result files, optional labels and --json. Out: text
  or JSON comparison. Tests: 9.
- `winrule_table.py` (night-queue2/out) - builds the win-rule table for a
  cheaper arm against a reference arm over 14 paired tasks, with every
  possible discordant split and its exact p-value per cell. In: --k-tokens,
  optional reference tokens. Out: printed table, plus a plain-English win
  sentence per cell. Tests: 21.
- `report_fill.py` (night-queue6/out) - fills REPORT_TEMPLATE.md from a
  results CSV (task, arm, vault_pass, tokens), leaving fields the CSV can't
  answer as TBD for a human. In: results CSV, optional template path and arm
  names. Out: filled markdown report. It imports compare_runs.py and
  winrule_table.py rather than copying them, so it isn't standalone.
  Tests: 14.
- `report_by_repo.py` (round12/out) - per-repo, per-lane report from
  routes.csv rows and receipts lines, including tokens per accepted change.
  In: routes.csv and/or a receipts file. Out: report text or file. Tests: 24.

## Analysis and token accounting

- `stats_tools.py` (night-queue/out) - library, no CLI: exact small-sample
  statistics for paired comparisons (McNemar, sign test, Clopper-Pearson
  intervals, seeded paired bootstraps, smallest detectable differences).
  In: counts, differences, or token pairs, depending on the function. Out:
  p-values, intervals, tables. Tests: 19.
- `meter_v3.py` (latest copy night-queue2/out, version 3.1; an older copy
  sits in night-queue/out with 25 tests) - sums Claude token usage for
  session ids, subagents included, priced per model into cost units. In:
  session ids, optional --root, --ratios, --no-per-call. Out: one JSON
  object per session. Cost units are a proxy, not a bill, per its docstring.
  Tests: 30.
- `meter_v2.py` (round12/out) - the version 2 meter: same token totals, one
  ratio set for every model, plus cache-write split and per-call rows. In:
  session ids, optional --root, --ratios, --no-per-call. Out: one JSON
  object per session. Superseded by meter_v3.py but still on disk.
  Tests: 15.

## Test-named helper (not counted in the 19)

- `test_vault_special_case.py` (night-queue3/out) - despite the name it's
  half helper, half tests: `check_special_case` builds the hard-coded
  special-case patch with degenerate_patches.py and scores it with a
  caller-supplied command, so trying it on a real task is one call. In:
  source dir, target files, function name, input/output pair, scoring argv.
  Out: result with passed flag and return code. Tests: 12 in the same file.

## New in queue 7 (Dec 14, 2026)

- `config_diff.py` (night-queue7/out): line-level diff of two YAML configs,
  exits 1 if more than N top-level keys differ (default 1). In: two config
  files. Out: unified diff plus differing-keys verdict. Tests: 23, run and
  passing. Verified against the queue 7 F-arm configs: each arm differs from
  F0 in exactly 1 top-level key.
- `results_csv_builder.py` (night-queue7/out): builds the results CSV
  report_fill.py expects from a PASS/FAIL scoring log plus trajectories,
  tokens via traj_tokens.py when usage exists. In: log, trajectory dir, arm
  name. Out: task,arm,vault_pass,tokens CSV. Tests: 33, run and passing.
- `run_all_tests.sh` (night-queue7/out): runs every test_*.py in a folder
  one at a time, summary plus non-zero exit on any failure. In: folder. Out:
  per-file PASS/FAIL and summary. No test file of its own; smoke-tested with
  passing and failing folders, and it ran queue 7's 56 tests green.

## Major non-tool artifacts on disk (short list)

- `ratios.json` (round12/out) and `ratios_checked.json` (round13/out): the
  cost-ratio tables the meters read.
- `FREEHAND_F1_CONFIG.yaml` (night-queue4/out): an agent config, not code.
- `REPORT_TEMPLATE.md` (night-queue2/out): the template report_fill.py fills.
- `MINI_DEFAULT_TEMPLATES.md` (night-queue6/out): the captured default
  templates the queue 7 configs are built from.
- One `MUSE_LOG.md` per queue, plus dozens of notes .md files across the
  out directories. I listed their names but didn't open them for this index,
  so I'm not summarizing them here.

## Flags

- Repo-only tools are likely missing, as said up top: route_log.py and
  meter.py v1 are referenced but not on disk in the directories I opened.
- Queue 7's configs (mini_F0 to F3, mini_T4k) and fixtures/ aren't tools
  and aren't indexed as such; see CONFIG_DIFF_TABLE.md and fixtures/README.md.
- Several trajectory and receipt tools say in their own docstrings that
  their input shapes are UNVERIFIED against a real file. That's their label,
  carried here, not a new finding.
- Test counts are counted-not-run and unverified as pass claims. If you want
  a verified column, somebody has to actually run the suites.
