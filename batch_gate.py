#!/usr/bin/env python3
"""Gate a kernel folder before upload: no leaks, no secrets, no git.

Usage:
    python3 batch_gate.py kernel_folder/ --config gate.json

Exit 0 means clean. Exit 1 means findings, printed one per line.
Exit 2 means the gate itself could not run (bad folder, bad
config), which must never look like a pass.

All patterns come from the config file. Nothing about which
paths, task ids, or secret shapes matter is hardcoded here, so
the sealed list never has to live in this script and each batch
can carry its own config. The config is required, and a config
with no patterns at all is an error: a gate that checks nothing
is worse than no gate, because it prints clean.

    {
      "forbidden_path_patterns": ["**/hidden_tests/**", "*vault*"],
      "sealed_task_ids": ["task-id-one", "task-id-two"],
      "sealed_id_patterns": ["sealed-[0-9]+"],
      "forbidden_content_patterns": ["hidden test", "vault answer"],
      "secret_patterns": ["AKIA[0-9A-Z]{16}", "-----BEGIN .*PRIVATE KEY"],
      "max_file_bytes": 10485760
    }

Checks, for every file under the folder:

- git history: any .git entry, file or directory, at any depth.
  Its contents are not scanned further; its presence is the
  finding.
- forbidden paths: the relative path matches a
  forbidden_path_patterns glob (fnmatch, with ** treated as *).
  This is the hidden-test-path check.
- sealed task ids: a literal id from sealed_task_ids appears in
  the relative path or in file content, or content matches a
  sealed_id_patterns regex.
- forbidden content: content matches a
  forbidden_content_patterns regex, case-insensitive.
- secrets: content matches a secret_patterns regex.
- symlinks: any symlink is a finding and is never followed,
  since it can pull files from outside the folder into an
  upload.
- oversized files: a file over max_file_bytes (default 10 MB)
  is a finding instead of being skipped, so nothing goes up
  unscanned. Raise the limit in config if a legit file needs it.
- an empty folder is a finding; uploading nothing is a mistake,
  not a clean batch.

Findings never echo the matched secret or sealed id. They name
the category, the file, and the line or pattern index, and a
sealed id inside a path is redacted in the printed path, so the
gate's own output is safe to paste into a log or a doc. Keep the
config itself outside the upload folder: it contains the sealed
ids, and if it sits inside, the gate will flag it, correctly.

Content is read as bytes and decoded with errors ignored, so
binary files are scanned too rather than skipped. Regexes are
Python re syntax. Path globs match the whole relative path and
each path component, so "*vault*" catches a vault directory at
any depth.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

CONFIG_KEYS = {
    "forbidden_path_patterns", "sealed_task_ids",
    "sealed_id_patterns", "forbidden_content_patterns",
    "secret_patterns", "max_file_bytes",
}
DEFAULT_MAX_FILE_BYTES = 10 * 1024 * 1024


def load_config(data):
    """Compiled config dict from parsed JSON. Raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise ValueError("unknown config keys: "
                         + ", ".join(unknown) + " (allowed: "
                         + ", ".join(sorted(CONFIG_KEYS)) + ")")
    config = {}
    for key in ("forbidden_path_patterns", "sealed_task_ids",
                "sealed_id_patterns", "forbidden_content_patterns",
                "secret_patterns"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(
                isinstance(item, str) and item for item in value):
            raise ValueError(f"{key} must be a list of non-empty "
                             "strings")
        config[key] = value
    if not any(config[key] for key in config):
        raise ValueError(
            "config defines no patterns; a gate that checks "
            "nothing must not print clean. Add at least one of: "
            + ", ".join(sorted(CONFIG_KEYS - {"max_file_bytes"})))
    for key in ("sealed_id_patterns", "forbidden_content_patterns",
                "secret_patterns"):
        compiled = []
        for index, pattern in enumerate(config[key]):
            try:
                compiled.append(re.compile(pattern, re.IGNORECASE))
            except re.error as error:
                raise ValueError(f"{key}[{index}] is not a valid "
                                 f"regex: {error}")
        config[key + "_re"] = compiled
    limit = data.get("max_file_bytes", DEFAULT_MAX_FILE_BYTES)
    if not isinstance(limit, int) or isinstance(limit, bool) \
            or limit <= 0:
        raise ValueError("max_file_bytes must be a positive integer")
    config["max_file_bytes"] = limit
    return config


def _redact(text, sealed_ids):
    for sealed in sealed_ids:
        text = text.replace(sealed, "[sealed]")
    return text


def _path_matches(rel_posix, patterns):
    parts = rel_posix.split("/")
    for index, pattern in enumerate(patterns):
        glob = pattern.replace("**", "*")
        # "**/hidden_tests/**" must also match at the folder root,
        # where there is no leading component for the first star.
        variants = {glob, glob.removeprefix("*/"),
                    glob.removesuffix("/*"),
                    glob.removeprefix("*/").removesuffix("/*")}
        if any(fnmatch.fnmatch(rel_posix, variant)
               or fnmatch.fnmatch(rel_posix, "*/" + variant)
               or any(fnmatch.fnmatch(part, variant)
                      for part in parts)
               for variant in variants):
            return index
    return None


def check_folder(folder, config):
    """Findings for a folder, as a list of strings. Empty is clean.

    Pure apart from reading the folder. config comes from
    load_config().
    """
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"not a directory: {folder}")
    sealed = config["sealed_task_ids"]
    findings = []
    files_seen = 0

    def shown(rel_posix):
        return _redact(rel_posix, sealed)

    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if ".git" in path.relative_to(root).parts:
            if path.name == ".git" or \
                    path.relative_to(root).parts[-2:-1] == (".git",):
                # Report the .git entry itself once, not every
                # file inside it.
                if path.name == ".git":
                    findings.append(
                        f"git_history: {shown(rel)} "
                        "(remove it; history can carry anything)")
            continue
        if path.is_symlink():
            findings.append(f"symlink: {shown(rel)} "
                            "(not followed; replace with a real "
                            "file or remove it)")
            continue
        match = _path_matches(rel, config["forbidden_path_patterns"])
        if match is not None:
            findings.append(
                f"forbidden_path: {shown(rel)} "
                f"(forbidden_path_patterns[{match}])")
        for sealed_id in sealed:
            if sealed_id in rel:
                findings.append(
                    f"sealed_task_id_in_path: {shown(rel)}")
                break
        if not path.is_file():
            continue
        files_seen += 1
        size = path.stat().st_size
        if size > config["max_file_bytes"]:
            findings.append(
                f"unscanned_large_file: {shown(rel)} is {size} "
                f"bytes, over max_file_bytes="
                f"{config['max_file_bytes']}; raise the limit in "
                "config to scan it, do not upload it unscanned")
            continue
        try:
            text = path.read_bytes().decode("utf-8", errors="ignore")
        except OSError as error:
            findings.append(f"unreadable_file: {shown(rel)} "
                            f"({error})")
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            for sealed_id in sealed:
                if sealed_id in line:
                    findings.append(
                        f"sealed_task_id: {shown(rel)}:{number}")
                    break
            for key, category in (
                    ("sealed_id_patterns", "sealed_id_pattern"),
                    ("forbidden_content_patterns",
                     "forbidden_content"),
                    ("secret_patterns", "secret")):
                for index, pattern in enumerate(config[key + "_re"]):
                    if pattern.search(line):
                        findings.append(
                            f"{category}: {shown(rel)}:{number} "
                            f"({key}[{index}])")
    if files_seen == 0 and not findings:
        findings.append("empty_folder: no files to upload")
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check a kernel folder before upload: no "
                    "forbidden paths, sealed task ids, secrets, "
                    "or git history. Patterns come from --config.")
    parser.add_argument("folder", help="kernel folder to check")
    parser.add_argument("--config", required=True,
                        help="JSON config with the patterns to "
                             "enforce (keep it outside the folder)")
    args = parser.parse_args(argv)
    try:
        config = load_config(json.loads(
            Path(args.config).read_text(encoding="utf-8")))
        findings = check_folder(args.folder, config)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for finding in findings:
        print(finding)
    if findings:
        print(f"batch_gate: {len(findings)} finding(s) in "
              f"{args.folder}; do not upload")
        return 1
    print(f"batch_gate: clean: {args.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
