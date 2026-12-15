#!/usr/bin/env python3
"""Run the three pre-upload checks on one staging dir, in one command.

Usage:
    python3 pre_upload_check.py staging/
    python3 pre_upload_check.py staging/ --gate-config gate.json
    python3 pre_upload_check.py staging/ --task-id-regex 'TASK-[0-9]+'
    python3 pre_upload_check.py staging/ --patterns patterns.json

Prints one section per check, then PASS or FAIL with the reasons.
Exit 0 means PASS, exit 1 means FAIL. A missing or broken piece is
a FAIL with a reason, never a crash and never a quiet pass.

Assumed staging layout, based on what the three modules actually
expect:

    staging/
      kernel-metadata.json   required; validated by
                             kernel_metadata_gen.validate()
      run_batch.py           whatever code_file in the metadata
                             names; it must exist in staging/
      trajectories/*.json    at least one trajectory JSON; each
                             one is scanned with
                             trajectory_redactor
      ...anything else       scanned by batch_gate like the rest

    gate.json                NOT in staging/. batch_gate's config
                             holds the sealed ids, so it lives
                             outside the upload folder; if you put
                             it inside, batch_gate will flag it,
                             correctly. Point at it with
                             --gate-config, or leave a file named
                             gate.json next to staging/ and it'll
                             be found there.

What each check really calls (nothing here reimplements them):

- batch_gate: load_config() on the gate config JSON, then
  check_folder(staging, config). Any finding is a FAIL. The config
  is required by batch_gate itself, and a config with no patterns
  is rejected by load_config, so there's no way for this check to
  pass by checking nothing. If no config is found, that's a FAIL
  reason, not a skip.
- trajectory_redactor: this one doesn't fit a staging-dir check
  cleanly, because it has no check or scan mode; it's a transform
  that takes one trajectory JSON and returns a redacted copy. So
  the closest real entry point is what gets used: build_patterns()
  (plus load_patterns() if you pass --patterns), then redact() on
  each trajectory. If redact() would change anything, the counts
  come back non-zero and that's a FAIL: the file still holds
  material the redactor would strip, so it isn't ready to upload
  as-is. This tool doesn't write the redacted version for you;
  run trajectory_redactor.py yourself, then re-run this check.
  Counts are printed by category only, never the values. Without
  --task-id-regex or a patterns file, only the built-in categories
  (work paths, hidden-test-shaped names) are covered, and task ids
  pass through untouched; the output says so when that's the case.
  Trajectories are the JSON files under staging/trajectories/ plus
  any file anywhere in staging/ whose name contains "trajectory"
  and ends in .json. Finding none is a FAIL, because then this
  check didn't run on anything.
- kernel_metadata_gen: validate() on staging/kernel-metadata.json.
  Any problem it returns is a FAIL, including lines it prefixes
  with "warning:", because that's how its own --check mode treats
  them (non-empty problem list, exit 1). On top of that, this tool
  checks the code_file the metadata names actually exists in
  staging/; validate() can't know that, and uploading metadata
  that points at a missing file is a wasted push.

UNTESTED against a real staging dir. It's only been run on the
invented fixtures in test_pre_upload_check.py, so the layout above
is an assumption, not something a real upload has confirmed.

Python 3.10, standard library only. The three modules it imports
(batch_gate, trajectory_redactor, kernel_metadata_gen) sit next to
this file so it works standalone.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import batch_gate
import kernel_metadata_gen
import trajectory_redactor


def _find_gate_config(staging, gate_config):
    """Gate config path: the flag if given, else a sibling gate.json."""
    if gate_config:
        return Path(gate_config)
    sibling = staging.parent / "gate.json"
    if sibling.is_file():
        return sibling
    return None


def check_batch_gate(staging, gate_config=None):
    """(ok, lines) from batch_gate.load_config + check_folder."""
    config_path = _find_gate_config(staging, gate_config)
    if config_path is None:
        return False, [
            "no gate config found: pass --gate-config PATH or put "
            "gate.json next to the staging dir (not inside it); "
            "batch_gate can't run without one"]
    try:
        config = batch_gate.load_config(json.loads(
            config_path.read_text(encoding="utf-8")))
        findings = batch_gate.check_folder(staging, config)
    except (OSError, ValueError) as error:
        return False, [f"batch_gate couldn't run: {error}"]
    if findings:
        return False, [f"config {config_path}"] + findings
    return True, [f"clean under config {config_path}"]


def _trajectory_files(staging):
    """Trajectory JSONs: trajectories/*.json plus *trajectory*.json."""
    found = set()
    traj_dir = staging / "trajectories"
    if traj_dir.is_dir():
        found.update(p for p in traj_dir.rglob("*.json")
                     if p.is_file())
    found.update(p for p in staging.rglob("*trajectory*.json")
                 if p.is_file())
    return sorted(found)


def check_trajectories(staging, patterns=None, task_id_regex=None):
    """(ok, lines) from trajectory_redactor.build_patterns + redact.

    A trajectory fails if redact() would change it: the counts say
    what's still in there, by category, without showing values.
    """
    try:
        file_patterns = (trajectory_redactor.load_patterns(patterns)
                         if patterns else [])
        specs = trajectory_redactor.build_patterns(
            file_patterns, task_id_regex)
    except ValueError as error:
        return False, [f"trajectory_redactor couldn't run: {error}"]
    files = _trajectory_files(staging)
    if not files:
        return False, [
            "no trajectory JSONs found (looked in trajectories/ "
            "and for *trajectory*.json); nothing was scanned, so "
            "this can't pass"]
    lines = []
    ok = True
    for path in files:
        rel = path.relative_to(staging).as_posix()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            ok = False
            lines.append(f"{rel}: isn't readable JSON ({error})")
            continue
        _redacted, counts = trajectory_redactor.redact(data, specs)
        hits = {name: count for name, count in counts.items()
                if count}
        if hits:
            ok = False
            detail = ", ".join(f"{name}: {count}"
                               for name, count in hits.items())
            lines.append(
                f"{rel}: still holds material the redactor would "
                f"strip ({detail}); redact it before upload")
    if ok:
        lines.append(f"{len(files)} trajectory file(s) clean")
    if not patterns and not task_id_regex:
        lines.append(
            "note: only the built-in redactor categories ran; "
            "task ids aren't covered without --task-id-regex or "
            "--patterns")
    return ok, lines


def check_metadata(staging):
    """(ok, lines) from kernel_metadata_gen.validate + code_file."""
    path = staging / "kernel-metadata.json"
    if not path.is_file():
        return False, ["kernel-metadata.json is missing from the "
                       "staging dir"]
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return False, [f"kernel-metadata.json isn't readable "
                       f"JSON ({error})"]
    problems = kernel_metadata_gen.validate(metadata)
    lines = list(problems)
    ok = not problems
    if isinstance(metadata, dict):
        code_file = metadata.get("code_file")
        if isinstance(code_file, str) and code_file:
            if not (staging / code_file).is_file():
                ok = False
                lines.append(
                    f"code_file {code_file!r} named in the "
                    "metadata doesn't exist in the staging dir")
    if ok:
        lines.append("kernel-metadata.json valid, code_file "
                     "present")
    return ok, lines


def run_checks(staging, gate_config=None, patterns=None,
               task_id_regex=None):
    """(passed, sections) where sections is [(name, ok, lines)]."""
    staging = Path(staging)
    if not staging.is_dir():
        return False, [("staging dir", False,
                        [f"not a directory: {staging}"])]
    sections = [
        ("batch_gate",) + check_batch_gate(staging, gate_config),
        ("trajectory_redactor",) + check_trajectories(
            staging, patterns, task_id_regex),
        ("kernel_metadata",) + check_metadata(staging),
    ]
    return all(ok for _name, ok, _lines in sections), sections


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run batch_gate, trajectory_redactor and "
                    "kernel_metadata_gen validation on a staging "
                    "dir and print PASS or FAIL with reasons.")
    parser.add_argument("staging", help="staging dir to check")
    parser.add_argument("--gate-config",
                        help="batch_gate config JSON (default: "
                             "gate.json next to the staging dir; "
                             "keep it outside the staging dir)")
    parser.add_argument("--patterns",
                        help="trajectory_redactor patterns JSON")
    parser.add_argument("--task-id-regex",
                        help="regex matching your task ids, for "
                             "the trajectory scan")
    args = parser.parse_args(argv)
    passed, sections = run_checks(
        args.staging, gate_config=args.gate_config,
        patterns=args.patterns,
        task_id_regex=args.task_id_regex)
    for name, ok, lines in sections:
        print(f"{name}: {'ok' if ok else 'FAIL'}")
        for line in lines:
            print(f"  {line}")
    if passed:
        print("PASS")
        return 0
    reasons = sum(len(lines) for _name, ok, lines in sections
                  if not ok)
    print(f"FAIL: {reasons} reason line(s) above; don't upload")
    return 1


if __name__ == "__main__":
    sys.exit(main())
