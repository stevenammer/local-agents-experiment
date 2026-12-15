# Run ledger schema

`ledger.py` keeps an append-only JSONL file: one JSON object per
line, one line per finished run. The tool only ever appends. It
doesn't rewrite, reorder, or delete existing lines, and it doesn't
merge duplicates, because it can't tell a double-added record from
a genuine repeat run. If a record is wrong, the honest fix is a
new ledger or a manual edit you make yourself, not a silent
rewrite by the tool.

## Fields

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `batch` | string | yes | Non-empty. Names the batch the run belonged to, for example `kaggle-v3`. |
| `arm` | string | yes | Non-empty. Names the config arm, for example `F0`. Summaries group by this. |
| `config_sha256` | string | yes | Exactly 64 hex characters: the SHA-256 of the config file used. Stored lowercased. The tool checks the shape only; it doesn't hash anything itself, so a well-formed hash of the wrong file still passes. That's on the caller. |
| `task_id` | string | yes | Non-empty. Whatever id the harness uses for the task. |
| `vault_result` | string | yes | Exactly `pass` or `fail` (case-insensitive on input, stored lowercase). No other values; a run that never reached the vault still needs a call here, so pick `fail` and let `exit_class` say why, or don't add the record yet. |
| `exit_class` | string | yes | One token, no spaces, for example `CLEAN_SUBMIT` or `CONTEXT_OVERFLOW`. Deliberately not an enum in the tool: the set of exit classes belongs to the harness and will grow, and the ledger shouldn't need an edit every time it does. Consistency is on the caller; `summarize-by-arm` counts whatever spellings it finds, so two spellings of the same class show up as two classes. |
| `minutes` | number | yes | Finite and `>= 0`. Wall-clock minutes for the run, fractional allowed. Booleans and strings like `"12"` are rejected. |
| `recorded_at` | string | no | ISO 8601 with a timezone offset or `Z`, for example `2026-12-14T22:40:00Z`. Stored normalized to UTC. A naive timestamp with no offset is rejected, because it doesn't say when anything happened. The `add` command fills in the current UTC time if you don't pass `--recorded-at`. |

Unknown fields are rejected rather than carried along, so a typo'd
field name can't silently drop data. Missing required fields are
rejected too. Leading and trailing whitespace is trimmed from
string fields.

## Example line

```json
{"batch": "kaggle-v3", "arm": "F0", "config_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "task_id": "toy-1", "vault_result": "pass", "exit_class": "CLEAN_SUBMIT", "minutes": 12.5, "recorded_at": "2026-12-14T22:40:00Z"}
```

The hash above is a shape example, not the hash of any real
config. UNTESTED against a real production ledger, because there
isn't one yet; the shape is the one the queue 9 job specified.

## Commands

```text
python3 ledger.py --file runs.jsonl add --batch b1 --arm F0 \
    --config-sha256 <64 hex chars> --task-id toy-1 \
    --vault pass --exit-class CLEAN_SUBMIT --minutes 12.5
python3 ledger.py --file runs.jsonl list [--batch B] [--arm A] \
    [--vault pass|fail] [--exit-class C] [--json]
python3 ledger.py --file runs.jsonl summarize-by-arm \
    [--batch B] [--json]
```

`--file` defaults to `ledger.jsonl` and can go before or after
the subcommand. `add` creates the file and its parent directories
if they don't exist. `list` and `summarize-by-arm` on a missing
file are an error, not an empty result, so a typo'd path can't
look like zero runs.

`summarize-by-arm` reports, per arm: runs, pass and fail counts,
pass rate, total and mean minutes, how many distinct batches and
task ids the arm appears in, and counts per exit class.

## Malformed lines

A line that isn't valid JSON, is blank, or fails field validation
is malformed. `list` and `summarize-by-arm` report each malformed
line on stderr with its line number, skip it, and still print
results for the valid records. `add` warns about pre-existing
malformed lines and appends anyway. All three exit 2 when
malformed lines are present, so a script can't mistake a partly
broken ledger for a clean one. Nothing is repaired or removed
automatically.

If the file doesn't end in a newline, `add` writes a newline
before the new record so it doesn't get glued onto the last line.
The existing bytes aren't changed.

## Exit codes

- `0`: clean.
- `2`: bad arguments, validation failure, unreadable or missing
  file (for read commands), or malformed existing lines.

## Limits

No network access. No locking: appends are a single write each,
but concurrent writers aren't coordinated, and that behavior is
UNTESTED under real contention. Reading loads the whole file,
which is fine at run-ledger scale and wouldn't be at log scale.
