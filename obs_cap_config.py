#!/usr/bin/env python3
"""Generate a one-key observation-cap override, verified.

Usage:
    python3 obs_cap_config.py --cap 3000 \
        --template '...{head}...{tail}...' \
        [--key-path model.observation_template] \
        [--base F0.yaml] [--out cap3000.yaml]
    python3 obs_cap_config.py --cap 3000 --placeholder

Why: queue 20 (doc 44) job 4, feeding the cap arm plan
from queue 19. The override is a top-level model: file
carrying one leaf key, so the arm is one config change
against the control. This tool writes that file and
then proves, with config_diff.py's semantics, that
exactly one top-level key differs from the base.

What isn't opened, stated plainly: the real key names
are NOT OPENED here. Doc 43 (OPENED) says the
observation template lives in model.observation_template
of the package mini.yaml and v4 passed an override file
with a model: {observation_template: ...} style shape,
so that's the default key path, but the package
mini.yaml itself and v4's template text are NOT OPENED
and aren't quoted or guessed here. Before any run,
check the key path against the real package mini.yaml
(the mini-swe-agent package's own config file, wherever
the installed package keeps it) and against the saved
trajectory config from a control run, which records
what the harness actually loaded. If either disagrees
with the default, pass --key-path with the real path;
the tool doesn't care what the segments are called.

The template text is likewise NOT OPENED, so this tool
won't invent one. Pass --template with the real
template copied from mini.yaml, with the cap numbers
replaced by {head}, {tail}, or {cap} placeholders; the
tool fills them in (head is cap//2, tail is the rest,
so cap 3000 gives 1500 and 1500, the split the queue 19
plan pre-declared). Edit nothing else in the template:
if the wording changes too, the arm is two changes and
the one-key proof below can't see it, because it counts
keys, not meaning. Without --template the tool refuses
to emit a config, unless --placeholder is passed
explicitly, which emits a file whose leaf value is the
literal marker __REPLACE_WITH_REAL_TEMPLATE__ plus the
head and tail numbers in a comment. That file is a
skeleton for editing, never a runnable arm config, and
the tool says so on stderr. If the real key turns out
to hold a plain number instead of a template, pass
--leaf-value cap and the leaf is the cap integer.

Verification, config_diff semantics: top-level keys are
column-0 "key:" lines, each owning the lines until the
next top-level key; blank and comment-only lines don't
count. The generated override must contain exactly one
top-level key and exactly one leaf key path. When
--base F0.yaml is given, the tool simulates the merge
conservatively by replacing the base's whole block for
that top-level key with the override's block, then
counts differing top-level keys between base and
simulated merge. A real deep merge changes less than
that simulation, so if the simulation says one key,
the real merge touches at most that one top-level key.
If the base has no such top-level key, the merge adds
it, which still counts as the one differing key and is
reported as added, not hidden. Without --base, the
verify line says base NOT OPENED and only the override
side is proven. Verification failure exits 2 and the
file isn't written, so a bad override can't sit on disk
looking ready.

Output: the override YAML to --out, or stdout when no
--out is given, plus one verify line on stderr either
way so stdout stays clean YAML:
    verify: top_level_keys=1 leaf=model.observation_template
    cap=3000 head=1500 tail=1500 differing_top_level_keys=1
    base=opened|not_opened template=supplied|placeholder
The YAML itself carries a comment header repeating the
NOT OPENED warnings, so the file can't be separated
from its caveats.

Fail-closed rules: cap must be a positive integer, key
path segments must be plain identifiers (letters,
digits, underscore, hyphen, starting with a letter or
underscore), a template with an unknown placeholder or
unbalanced braces fails, and an unreadable base fails.
Exit codes: 0 = written and verified, 2 = bad input or
verification failure. UNTESTED against mini-swe-agent;
nothing here runs a batch.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import re
import string
import sys
from pathlib import Path

SEGMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
KEY_RE = re.compile(
    r"^(?:\"([^\"]+)\"|'([^']+)'"
    r"|([A-Za-z0-9_][A-Za-z0-9_.-]*))\s*:(?:\s|$)")
PLACEHOLDER = "__REPLACE_WITH_REAL_TEMPLATE__"


def top_level_blocks(text):
    """{key: [meaningful lines]} with config_diff rules."""
    blocks = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") \
                or stripped in ("---", "..."):
            continue
        match = None
        if not line[0].isspace():
            match = KEY_RE.match(line)
        if match:
            current = next(g for g in match.groups()
                           if g is not None)
            blocks.setdefault(current, [])
        elif current is None:
            current = "<preamble>"
            blocks.setdefault(current, [])
        blocks[current].append(line.rstrip())
    return blocks


def differing_keys(base_text, merged_text):
    base = top_level_blocks(base_text)
    merged = top_level_blocks(merged_text)
    keys = set(base) | set(merged)
    return sorted(k for k in keys
                  if base.get(k) != merged.get(k))


def simulate_merge(base_text, override_text, top_key):
    """Base text with one top-level block replaced.

    Conservative: a real deep merge changes less, so a
    one-key result here bounds the real merge too.
    """
    override_lines = [
        line for line in override_text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    out = []
    replaced = False
    skipping = False
    for line in base_text.splitlines():
        match = None
        if line and not line[0].isspace():
            match = KEY_RE.match(line)
        if match:
            key = next(g for g in match.groups()
                       if g is not None)
            skipping = (key == top_key)
            if skipping and not replaced:
                out.extend(override_lines)
                replaced = True
        if not skipping:
            out.append(line)
    if not replaced:
        out.extend(override_lines)
    return "\n".join(out) + "\n", replaced


def render_template(template, cap, head, tail):
    fields = [name for _, name, _, _
              in string.Formatter().parse(template)
              if name is not None]
    unknown = set(fields) - {"cap", "head", "tail"}
    if unknown:
        raise ValueError(
            "template placeholder isn't cap, head, or "
            "tail: " + ", ".join(sorted(unknown)))
    try:
        return template.format(cap=cap, head=head,
                               tail=tail)
    except (ValueError, IndexError, KeyError) as exc:
        raise ValueError(f"template doesn't format: {exc}")


def render_override(key_path, leaf_lines, cap, head, tail,
                    template_kind):
    """Override YAML text. leaf_lines is the leaf value,
    already split into lines, or a single scalar line."""
    segments = key_path.split(".")
    lines = [
        "# Observation cap override, generated by "
        "obs_cap_config.py.",
        f"# cap={cap} head={head} tail={tail} "
        f"leaf={key_path}",
        "# Real key names NOT OPENED by the generator: "
        "check the",
        "# key path against the package mini.yaml and a "
        "saved control",
        "# trajectory config before any run. Template "
        f"text: {template_kind}.",
        "# UNTESTED against mini-swe-agent.",
    ]
    for depth, segment in enumerate(segments[:-1]):
        lines.append("  " * depth + segment + ":")
    leaf_indent = "  " * (len(segments) - 1)
    if len(leaf_lines) == 1 and leaf_lines[0].isdigit():
        lines.append(
            f"{leaf_indent}{segments[-1]}: {leaf_lines[0]}")
    else:
        lines.append(f"{leaf_indent}{segments[-1]}: |-")
        body_indent = "  " * len(segments)
        for line in leaf_lines:
            lines.append(body_indent + line if line else "")
    return "\n".join(lines) + "\n"


def build(cap, key_path, template, placeholder,
          leaf_value):
    """(override_text, head, tail, template_kind)."""
    if cap <= 0:
        raise ValueError("cap must be a positive integer")
    segments = key_path.split(".")
    if len(segments) < 2 or not all(
            SEGMENT_RE.match(s) for s in segments):
        raise ValueError(
            "key path needs at least two plain identifier "
            "segments, like model.observation_template")
    head = cap // 2
    tail = cap - head
    if leaf_value == "cap":
        if template is not None or placeholder:
            raise ValueError(
                "--leaf-value cap takes no template")
        return (render_override(
                    key_path, [str(cap)], cap, head, tail,
                    "not applicable, numeric leaf"),
                head, tail, "numeric")
    if template is not None and placeholder:
        raise ValueError(
            "pass --template or --placeholder, not both")
    if template is None and not placeholder:
        raise ValueError(
            "no template supplied and the real template "
            "is NOT OPENED here, so nothing was invented: "
            "pass --template with the real template from "
            "the package mini.yaml (cap numbers as "
            "{head}, {tail}, or {cap}), or --placeholder "
            "for an editable skeleton")
    if placeholder:
        leaf = [PLACEHOLDER,
                f"head={head} tail={tail} cap={cap}"]
        kind = "placeholder, replace before any run"
        return (render_override(key_path, leaf, cap, head,
                                tail, kind),
                head, tail, "placeholder")
    rendered = render_template(template, cap, head, tail)
    return (render_override(
                key_path, rendered.splitlines(), cap, head,
                tail, "supplied by caller, NOT OPENED here"),
            head, tail, "supplied")


def verify(override_text, key_path, base_text):
    """(differing count or None, added bool). Raises on
    an override that isn't exactly one top-level key."""
    blocks = top_level_blocks(override_text)
    top_key = key_path.split(".")[0]
    if list(blocks) != [top_key]:
        raise ValueError(
            "override doesn't hold exactly the one "
            "top-level key " + top_key)
    if base_text is None:
        return None, False
    merged, replaced = simulate_merge(
        base_text, override_text, top_key)
    differing = differing_keys(base_text, merged)
    if differing != [top_key]:
        raise ValueError(
            "merge would differ in top-level keys: "
            + ", ".join(differing))
    return 1, not replaced


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate a one-key observation-cap "
                    "override and verify it.")
    parser.add_argument("--cap", required=True, type=int)
    parser.add_argument(
        "--key-path", default="model.observation_template")
    parser.add_argument("--template", default=None)
    parser.add_argument("--placeholder",
                        action="store_true")
    parser.add_argument("--leaf-value",
                        choices=("template", "cap"),
                        default="template")
    parser.add_argument("--base", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        override, head, tail, kind = build(
            args.cap, args.key_path, args.template,
            args.placeholder, args.leaf_value)
        base_text = None
        if args.base is not None:
            base_text = args.base.read_text(
                encoding="utf-8")
        differing, added = verify(
            override, args.key_path, base_text)
    except (ValueError, OSError,
            UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if kind == "placeholder":
        print("warning: placeholder skeleton, not a "
              "runnable arm config; replace the marker "
              "with the real template first",
              file=sys.stderr)
    if args.out is not None:
        try:
            args.out.write_text(override, encoding="utf-8")
        except OSError as exc:
            print(f"error: can't write output: {exc}",
                  file=sys.stderr)
            return 2
    else:
        sys.stdout.write(override)
    print(
        f"verify: top_level_keys=1 leaf={args.key_path} "
        f"cap={args.cap} head={head} tail={tail} "
        f"differing_top_level_keys="
        f"{differing if differing is not None else 'unknown'} "
        f"base={'opened' if base_text is not None else 'not_opened'} "
        f"added_top_key={'yes' if added else 'no'} "
        f"template={kind}",
        file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
