#!/usr/bin/env python3
"""Generate and validate a Kaggle kernel-metadata.json.

Usage:
    python3 kernel_metadata_gen.py batch.json -o kernel-metadata.json
    python3 kernel_metadata_gen.py batch.json          # to stdout
    python3 kernel_metadata_gen.py --check kernel-metadata.json

The input is a small JSON object. Only id, title, and code_file
are required. Everything else has a batch-safe default: a private
Python script kernel, no GPU, no internet, no datasets.

    {
      "id": "someuser/batch-run-1",
      "title": "Batch Run 1",
      "code_file": "run_batch.py",
      "enable_gpu": true,
      "accelerator": "NvidiaTeslaT4",
      "dataset_sources": ["someuser/my-dataset"]
    }

"accelerator" is the input name; the metadata field it fills is
"machine_shape", which is the name in the queue 7
KAGGLE_API_CHEATSHEET.md field list. Passing "machine_shape" in
the input works too, but not both with different values. Giving
an accelerator turns enable_gpu on unless enable_gpu is set
false, which is an error rather than a silent contradiction.

Field names, the dataset_sources shape ("username/dataset-slug"),
and the accelerator examples follow that cheatsheet, which read
the official metadata docs. Two things stay UNVERIFIED there and
here. First, the docs example writes is_private, enable_gpu, and
enable_internet as the strings "false" while the field text talks
about true and false; this tool writes real JSON booleans and
accepts either form on input. Compare against a file from
`kaggle kernels init` or a pulled metadata file before the first
real push. Second, the known-accelerator list is the cheatsheet's
Sep 2026 list; an unlisted accelerator is a warning, not an
error, because the list will age and some shapes are restricted
to specific accounts anyway.

Validation is strict about shape and silent about nothing:
unknown input keys are an error (a typo like "enable_gpus" must
not quietly produce a CPU kernel), slugs must look like slugs,
code_file must match kernel_type (.py for script, .ipynb for
notebook), and dataset sources must be username/slug pairs.
Duplicate dataset sources are dropped with a warning. A title
whose dashed-lowercase form does not match the id slug is a
warning, since the cheatsheet says titles and slugs are linked
for new kernels.

Exit codes: 0 on success, 1 when --check finds problems, 2 when
the input cannot be read or fails validation.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# From KAGGLE_API_CHEATSHEET.md (queue 7), Sep 2026 list. Warning
# only when a value is not in here; see the module docstring.
KNOWN_ACCELERATORS = (
    "NvidiaTeslaT4", "NvidiaTeslaA100", "NvidiaL4", "NvidiaL4X1",
    "NvidiaH100", "NvidiaRtxPro6000", "TpuV5E8", "TpuV6E8",
)
INPUT_KEYS = {
    "id", "id_no", "title", "code_file", "language", "kernel_type",
    "is_private", "enable_gpu", "enable_internet", "accelerator",
    "machine_shape", "dataset_sources", "competition_sources",
    "kernel_sources", "model_sources",
}
REQUIRED_KEYS = ("id", "title", "code_file", "language",
                 "kernel_type", "is_private", "enable_gpu",
                 "enable_internet", "machine_shape",
                 "dataset_sources", "competition_sources",
                 "kernel_sources", "model_sources")
_SLUG = r"[a-z0-9]+(?:[-_][a-z0-9]+)*"
_ID_RE = re.compile(rf"^{_SLUG}/{_SLUG}$")
_SOURCE_RE = re.compile(rf"^{_SLUG}/{_SLUG}$")


def _as_bool(value, key):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ValueError(f"{key} must be true or false, got {value!r}")


def _slugify(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def generate(spec):
    """(metadata dict, warnings) from an input spec dict.

    Raises ValueError with every problem found, one per line, so
    one run shows all the fixes needed instead of the first.
    """
    if not isinstance(spec, dict):
        raise ValueError("input must be a JSON object")
    errors = []
    warnings = []
    unknown = sorted(set(spec) - INPUT_KEYS)
    if unknown:
        errors.append("unknown input keys: " + ", ".join(unknown)
                      + " (allowed: "
                      + ", ".join(sorted(INPUT_KEYS)) + ")")

    kernel_id = spec.get("id")
    if not isinstance(kernel_id, str) or not _ID_RE.match(kernel_id):
        errors.append("id must look like 'username/kernel-slug' "
                      f"(lowercase), got {kernel_id!r}")
    title = spec.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(f"title must be a non-empty string, "
                      f"got {title!r}")
    elif isinstance(kernel_id, str) and "/" in kernel_id:
        slug = kernel_id.split("/", 1)[1]
        if _slugify(title) != slug:
            warnings.append(
                f"title {title!r} slugifies to {_slugify(title)!r}, "
                f"not the id slug {slug!r}; titles and slugs are "
                "linked for new kernels, so Kaggle may rename one")

    kernel_type = spec.get("kernel_type", "script")
    if kernel_type not in ("script", "notebook"):
        errors.append("kernel_type must be 'script' or 'notebook', "
                      f"got {kernel_type!r}")
    language = spec.get("language", "python")
    if language != "python":
        errors.append(f"language must be 'python', got {language!r}")
    code_file = spec.get("code_file")
    if not isinstance(code_file, str) or not code_file.strip():
        errors.append(f"code_file must be a non-empty string, "
                      f"got {code_file!r}")
    else:
        want = ".py" if kernel_type == "script" else ".ipynb"
        if kernel_type in ("script", "notebook") \
                and not code_file.endswith(want):
            errors.append(f"code_file {code_file!r} should end "
                          f"with {want} for a {kernel_type} kernel")
        if ".." in Path(code_file).parts:
            errors.append(f"code_file {code_file!r} must stay "
                          "inside the kernel folder (no '..')")

    bools = {}
    for key, default in (("is_private", True),
                         ("enable_gpu", False),
                         ("enable_internet", False)):
        try:
            bools[key] = _as_bool(spec.get(key, default), key)
        except ValueError as error:
            errors.append(str(error))
            bools[key] = default

    accelerator = spec.get("accelerator", "")
    machine_shape = spec.get("machine_shape", "")
    for key, value in (("accelerator", accelerator),
                       ("machine_shape", machine_shape)):
        if not isinstance(value, str):
            errors.append(f"{key} must be a string, got {value!r}")
    accelerator = accelerator if isinstance(accelerator, str) else ""
    machine_shape = machine_shape if isinstance(machine_shape, str) \
        else ""
    if accelerator and machine_shape and accelerator != machine_shape:
        errors.append(f"accelerator {accelerator!r} and "
                      f"machine_shape {machine_shape!r} disagree; "
                      "pass only one")
    shape = accelerator or machine_shape
    if shape:
        if "enable_gpu" in spec and not bools["enable_gpu"] \
                and not shape.startswith("Tpu"):
            errors.append(f"accelerator {shape!r} needs a GPU but "
                          "enable_gpu is false")
        elif "enable_gpu" not in spec:
            bools["enable_gpu"] = True
        if shape not in KNOWN_ACCELERATORS:
            warnings.append(f"accelerator {shape!r} is not in the "
                            "known list from the queue 7 cheatsheet; "
                            "it may be new, restricted, or a typo")
    elif bools["enable_gpu"]:
        warnings.append("enable_gpu is true with no accelerator; "
                        "Kaggle picks the default GPU shape")

    sources = {}
    for key in ("dataset_sources", "competition_sources",
                "kernel_sources", "model_sources"):
        value = spec.get(key, [])
        if not isinstance(value, list) or not all(
                isinstance(item, str) for item in value):
            errors.append(f"{key} must be a list of strings")
            value = []
        seen = []
        for item in value:
            if key in ("dataset_sources", "kernel_sources") \
                    and not _SOURCE_RE.match(item):
                errors.append(f"{key} entry {item!r} must look "
                              "like 'username/slug'")
            if item in seen:
                warnings.append(f"duplicate {key} entry {item!r} "
                                "dropped")
            else:
                seen.append(item)
        sources[key] = seen

    id_no = spec.get("id_no")
    if id_no is not None and (not isinstance(id_no, int)
                              or isinstance(id_no, bool)):
        errors.append(f"id_no must be an integer, got {id_no!r}")

    if errors:
        raise ValueError("\n".join(errors))
    metadata = {"id": kernel_id}
    if id_no is not None:
        metadata["id_no"] = id_no
    metadata.update({
        "title": title.strip(),
        "code_file": code_file,
        "language": language,
        "kernel_type": kernel_type,
        "is_private": bools["is_private"],
        "enable_gpu": bools["enable_gpu"],
        "enable_internet": bools["enable_internet"],
        "machine_shape": shape,
        "dataset_sources": sources["dataset_sources"],
        "competition_sources": sources["competition_sources"],
        "kernel_sources": sources["kernel_sources"],
        "model_sources": sources["model_sources"],
    })
    return metadata, warnings


def validate(metadata):
    """Problems with an existing metadata dict, as a list.

    Empty list means the required keys are present and shaped
    right. This reuses generate() so --check and generation can
    never drift apart; machine_shape is fed back as the
    accelerator.
    """
    if not isinstance(metadata, dict):
        return ["metadata is not a JSON object"]
    problems = [f"missing required key: {key}"
                for key in REQUIRED_KEYS if key not in metadata]
    if "id" not in metadata and "id_no" not in metadata:
        problems.append("one of id or id_no must be specified")
    spec = {key: value for key, value in metadata.items()
            if key in INPUT_KEYS}
    extra = sorted(set(metadata) - INPUT_KEYS)
    if extra:
        problems.append("unrecognized keys (kept by Kaggle, "
                        "unknown here): " + ", ".join(extra))
    try:
        _, warnings = generate(spec)
        problems += [f"warning: {warning}" for warning in warnings]
    except ValueError as error:
        problems += str(error).splitlines()
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate or check a Kaggle "
                    "kernel-metadata.json from a small JSON input.")
    parser.add_argument("input", help="input JSON file")
    parser.add_argument("-o", "--output",
                        help="write metadata here instead of stdout")
    parser.add_argument("--check", action="store_true",
                        help="validate an existing metadata file "
                             "instead of generating one")
    args = parser.parse_args(argv)
    try:
        data = json.loads(Path(args.input).read_text(
            encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"error: can't read {args.input}: {error}",
              file=sys.stderr)
        return 2
    if args.check:
        problems = validate(data)
        for problem in problems:
            print(problem)
        if problems:
            return 1
        print(f"{args.input}: ok")
        return 0
    try:
        metadata, warnings = generate(data)
    except ValueError as error:
        for line in str(error).splitlines():
            print(f"error: {line}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    text = json.dumps(metadata, indent=2) + "\n"
    if args.output:
        try:
            Path(args.output).write_text(text, encoding="utf-8")
        except OSError as error:
            print(f"error: can't write {args.output}: {error}",
                  file=sys.stderr)
            return 2
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
