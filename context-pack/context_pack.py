"""Build a small markdown context pack for a repo plus a spec file.

The pack doesn't try to summarize anything. It just gathers, in code,
the folder tree, the files a spec says to edit, and where each failing
test name lives, so a reader doesn't have to go hunting for them.

A file the spec says to edit is never dropped whole to fit the cap.
When it won't fit whole it goes into big-file mode instead: an outline
of its top-level lines, plus windows around identifier matches, sized
to the budget that's left. Non-edit content (the tree, test-style
excerpts) is cut whole first when doing that alone lets the edit
files stay whole.
"""

import argparse
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", "dist"}
TEST_DIRS = {"test", "tests", "__tests__"}
EDIT_PREFIX = "Edit only these files:"
TESTS_HEADER = "Tests that fail now and must pass:"
CONTEXT_LINES = 15
DEFAULT_MAX_CHARS = 12000
WINDOW_RADIUS = 15
STYLE_LINES = 30
MAX_DISPLAY_LINE = 240
MAX_OUTLINE_LINE = 200

# A small fixed list of words that carry no signal about where the
# relevant code lives. Spec boilerplate and code keywords are in here
# too, because a window around every "function" or "files" is noise.
STOPWORDS = {
    "about", "after", "again", "also", "because", "been", "before",
    "being", "between", "both", "class", "const", "could", "does",
    "doing", "done", "each", "edit", "else", "export", "exports",
    "fail", "failing", "fails", "file", "files", "from", "function",
    "have", "import", "into", "just", "like", "listed", "module",
    "more", "most", "must", "only", "other", "over", "pass",
    "require", "return", "should", "some", "such", "test", "tests",
    "than", "that", "their", "them", "then", "there", "these",
    "they", "this", "those", "through", "under", "until", "upon",
    "using", "very", "were", "what", "when", "where", "which",
    "while", "will", "with", "without", "would", "your",
}


def parse_spec(text):
    """Return (edit_files, test_names) pulled out of a spec's text.

    We don't guess at other shapes: the edit list is the last line that
    starts with the edit prefix, and the test names are the "- name"
    bullets after the tests header. Either part can be missing, and
    that's fine, we just return an empty list for it.
    """
    edit_files = []
    test_names = []
    in_tests = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(EDIT_PREFIX):
            rest = line[len(EDIT_PREFIX):].strip()
            # The real edit line keeps going after the file list, like
            # "src/a.js. Do not edit tests or other files." The list
            # ends at the first ". " (period then space), so the
            # sentence after it isn't read as a file name.
            if ". " in rest:
                rest = rest.split(". ", 1)[0]
            # A list with nothing after it ends in a period that isn't
            # part of the last file name, so drop exactly one dot.
            if rest.endswith("."):
                rest = rest[:-1]
            edit_files = [
                part.strip().strip("`'\"")
                for part in rest.split(",")
                if part.strip()
            ]
            in_tests = False
            continue
        if line == TESTS_HEADER:
            in_tests = True
            continue
        if in_tests:
            if line.startswith("- "):
                name = line[2:].strip().strip("`")
                if name:
                    test_names.append(name)
            elif line:
                # A non-bullet line means the list is over. We don't
                # keep scanning, or later bullets would sneak in.
                in_tests = False
    return edit_files, test_names


def _camel_pieces(word):
    """Split one word into camelCase pieces, keeping acronyms whole."""
    pieces = []
    for part in word.split("_"):
        pieces.extend(
            re.findall(
                r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+",
                part,
            )
        )
    return pieces


def extract_identifiers(spec_text, test_names):
    """Pull identifier words out of the spec and the failing test names.

    Words of 4 or more letters count, camelCase and snake_case words
    contribute their pieces as well as the whole word, and common
    English words are skipped with the fixed STOPWORDS list. The
    result is a set of lowercase strings to look for in edit files.
    """
    text = spec_text + "\n" + "\n".join(test_names)
    identifiers = set()
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_]*", text):
        candidates = [word.lower()]
        candidates.extend(p.lower() for p in _camel_pieces(word))
        for candidate in candidates:
            letters = sum(1 for ch in candidate if ch.isalpha())
            if letters >= 4 and candidate not in STOPWORDS:
                identifiers.add(candidate)
    return identifiers


def build_tree(repo):
    """Return the repo tree to depth 2 as a list of text lines.

    Junk folders aren't shown at all, and we don't descend past depth
    2, because the point is orientation, not a full inventory.
    """
    lines = [os.path.basename(os.path.abspath(repo)) + "/"]

    def entries(path):
        try:
            names = os.listdir(path)
        except OSError:
            return []
        kept = [n for n in names if n not in SKIP_DIRS]
        # Folders first, then files, each sorted, so the output doesn't
        # shuffle between runs.
        return sorted(
            kept,
            key=lambda n: (not os.path.isdir(os.path.join(path, n)), n),
        )

    for name in entries(repo):
        path = os.path.join(repo, name)
        if os.path.isdir(path):
            lines.append("  " + name + "/")
            for child in entries(path):
                suffix = "/" if os.path.isdir(os.path.join(path, child)) else ""
                lines.append("    " + child + suffix)
        else:
            lines.append("  " + name)
    return lines


def read_text(path):
    """Return a file's text, or None if it isn't readable text.

    Binary files don't belong in the pack, so a null byte near the
    start or a decode failure both count as "not text" here.
    """
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def is_test_file(rel_path):
    """Say whether a repo-relative path looks like a test file.

    We can't know a repo's conventions for sure, so we accept the
    common ones: a test folder, or a name carrying test or spec.
    """
    parts = rel_path.replace(os.sep, "/").split("/")
    if any(part in TEST_DIRS for part in parts[:-1]):
        return True
    base = parts[-1].lower()
    stem = base.rsplit(".", 1)[0]
    return (
        stem.startswith("test_")
        or stem.endswith("_test")
        or ".test." in base
        or ".spec." in base
        or stem in ("test", "spec")
    )


def iter_test_files(repo):
    """Yield repo-relative paths of test files, in sorted order.

    Skipped folders aren't searched, and sorting means the first match
    we report doesn't depend on filesystem order.
    """
    found = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), repo)
            if is_test_file(rel):
                found.append(rel)
    return sorted(found)


def find_test(repo, name):
    """Find the first test file and line containing a test name.

    Returns (rel_path, line_number, context_lines) or None. The context
    is 15 lines in total, centered on the match, and each context line
    is (line_number, text). Binary test files aren't searched.
    """
    half = CONTEXT_LINES // 2
    for rel in iter_test_files(repo):
        text = read_text(os.path.join(repo, rel))
        if text is None:
            continue
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if name in line:
                start = max(0, index - half)
                end = min(len(lines), start + CONTEXT_LINES)
                # Near the end of a file we can't center anymore, so
                # slide the window back to keep 15 lines when we can.
                start = max(0, end - CONTEXT_LINES)
                context = [
                    (i + 1, lines[i]) for i in range(start, end)
                ]
                return rel, index + 1, context
    return None


def _display(text, limit):
    """Truncate one displayed line so a minified line can't eat the cap."""
    if limit is not None and len(text) > limit:
        keep = max(0, limit - len(" ... [line truncated]"))
        return text[:keep] + " ... [line truncated]"
    return text


def numbered(lines, width=None, limit=None):
    """Format (line_number, text) pairs with right-aligned numbers."""
    if not lines:
        return "(empty file)"
    if width is None:
        width = len(str(lines[-1][0]))
    return "\n".join(
        "%*d: %s" % (width, number, _display(text, limit))
        for number, text in lines
    )


# Top-level lines worth an outline entry. Indented lines never count,
# which is what keeps methods and nested functions out. The patterns
# cover JS/TS/MJS and Python; other files get whatever matches, which
# is a fair best effort rather than a promise.
_OUTLINE_RE = re.compile(
    r"^(?:"
    r"(?:async\s+)?def\s+\w+"                      # Python def
    r"|(?:abstract\s+)?class\s+\w+"                # class
    r"|(?:declare\s+)?(?:export\s+)?(?:default\s+)?"
    r"(?:async\s+)?function\s*\*?\s*\w*"           # function
    r"|export\s+"                                  # any export line
    r"|module\.exports(?:\.\w+)?\s*="              # module.exports
    r"|exports\.\w+\s*="                           # exports.name
    r"|(?:interface|enum)\s+\w+"                   # TS interface/enum
    r"|type\s+[A-Z]\w*\s*(?:=|\{|extends\b)"       # TS type alias
    r"|(?:const|let|var)\s+\w+\s*=\s*(?:async\s+)?"
    r"(?:function\b|class\b|(?:\([^)]*\)|\w+)\s*=>)"  # arrow/function const
    r")"
)


def outline_entries(lines):
    """Return [(line_number, text)] for top-level definition lines."""
    entries = []
    for index, line in enumerate(lines):
        if line and not line[0].isspace() and _OUTLINE_RE.match(line):
            entries.append((index + 1, line.rstrip()))
    return entries


def hit_windows(lines, identifiers):
    """Return merged windows around lines containing an identifier.

    Each window is a dict with start/end (0-based, end exclusive),
    the set of identifiers it hits, a score tuple for ordering, and
    the index of its best single line. Windows are 15 lines each side
    of a hit line, merged when they overlap or touch. Ordering is by
    how many distinct identifiers a window hits, then total per-line
    hits, then smaller window, then earlier in the file.
    """
    windows = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        matched = {ident for ident in identifiers if ident in lowered}
        if not matched:
            continue
        start = max(0, index - WINDOW_RADIUS)
        end = min(len(lines), index + WINDOW_RADIUS + 1)
        if windows and start <= windows[-1]["end"]:
            window = windows[-1]
            window["end"] = max(window["end"], end)
            window["matched"] |= matched
            window["line_hits"] += len(matched)
            window["hit_lines"] += 1
            if len(matched) > window["best_hits"]:
                window["best"] = index
                window["best_hits"] = len(matched)
        else:
            windows.append({
                "start": start,
                "end": end,
                "matched": set(matched),
                "line_hits": len(matched),
                "hit_lines": 1,
                "best": index,
                "best_hits": len(matched),
            })
    for window in windows:
        window["score"] = (
            len(window["matched"]),
            window["line_hits"],
            window["hit_lines"],
        )
    return windows


def _window_order(windows):
    """Sort windows best-first: most identifier hits wins."""
    return sorted(
        windows,
        key=lambda w: (
            tuple(-part for part in w["score"]),
            w["end"] - w["start"],
            w["start"],
        ),
    )


def _window_text(lines, window, width):
    pairs = [
        (i + 1, lines[i]) for i in range(window["start"], window["end"])
    ]
    return numbered(pairs, width=width, limit=MAX_DISPLAY_LINE)


def _merged_intervals(windows):
    """Merge overlapping or touching window intervals, in file order."""
    merged = []
    for window in sorted(windows, key=lambda w: w["start"]):
        if merged and window["start"] <= merged[-1]["end"]:
            merged[-1] = {
                "start": merged[-1]["start"],
                "end": max(merged[-1]["end"], window["end"]),
            }
        else:
            merged.append(
                {"start": window["start"], "end": window["end"]}
            )
    return merged


def _ranges_text(windows):
    return ", ".join(
        "%d-%d" % (w["start"] + 1, w["end"])
        for w in _merged_intervals(windows)
    )


def _covers_whole_file(windows, total_lines):
    covered = 0
    for window in sorted(windows, key=lambda w: w["start"]):
        if window["start"] > covered:
            return False
        covered = max(covered, window["end"])
    return covered >= total_lines


def shrunk_edit_section(rel, lines, identifiers, budget):
    """Build a big-file section for one edit file within budget chars.

    The file isn't dropped: an outline of its top-level lines plus
    windows around identifier matches are shown, windows are picked
    in identifier-hit order to fill the budget, and the section says
    plainly which line ranges are shown and that the rest was left
    out. If the budget is too small for even that, the section
    degrades to a heading, a note, and the single best line that
    fits, rather than blowing the cap.
    """
    heading = "### `%s`\n" % rel
    total_lines = len(lines)
    width = len(str(max(total_lines, 1)))
    outline = outline_entries(lines)
    candidates = _window_order(hit_windows(lines, identifiers))
    for rank, window in enumerate(candidates):
        window["rank"] = rank

    def outline_priority(entry):
        lowered = entry[1].lower()
        hits = sum(1 for ident in identifiers if ident in lowered)
        return (-hits, entry[0])

    outline_by_priority = sorted(outline, key=outline_priority)
    outline_rank = {
        entry: rank for rank, entry in enumerate(outline_by_priority)
    }

    if budget < 520:
        # Degraded mode: heading, honest note, and the best line we
        # can fit (the strongest identifier hit, else the first
        # outline line). Hard-truncated to the budget as a last step.
        note = (
            "\nBig-file mode: this edit file is %d lines and doesn't "
            "fit whole, so it isn't dropped, but the cap only leaves "
            "room for the line below. The rest was left out.\n"
            % total_lines
        )
        body = heading + note
        best = None
        if candidates:
            best = candidates[0]["best"]
        elif outline_by_priority:
            best = outline_by_priority[0][0] - 1
        if best is not None and total_lines:
            room = budget - len(body) - 12
            if room > 20:
                body += "\n````\n%s\n````\n" % numbered(
                    [(best + 1, lines[best])], width=width, limit=room
                )
        return body[:budget]

    def assemble(selected_outline, selected_windows, extra_windows):
        shown = selected_windows + extra_windows
        if shown:
            ranges = _ranges_text(shown)
            if _covers_whole_file(shown, total_lines):
                rest = "Together the windows cover the whole file."
            else:
                rest = "The rest of the file was left out."
            intro = (
                "\nBig-file mode: this edit file is %d lines and "
                "doesn't fit whole, so it isn't dropped. Window lines "
                "shown: %s. %s\n" % (total_lines, ranges, rest)
            )
        else:
            intro = (
                "\nBig-file mode: this edit file is %d lines and "
                "doesn't fit whole, so it isn't dropped. No window "
                "lines fit the cap; the rest was left out.\n"
                % total_lines
            )
        parts = [heading, intro]
        parts.append("\nOutline (top-level lines):\n")
        if selected_outline:
            shown_outline = sorted(selected_outline)
            parts.append(
                "\n````\n%s\n````\n"
                % numbered(
                    shown_outline, width=width, limit=MAX_OUTLINE_LINE
                )
            )
            if len(selected_outline) < len(outline):
                parts.append(
                    "\nOutline truncated: showing %d of %d top-level "
                    "lines; identifier matches were kept first.\n"
                    % (len(selected_outline), len(outline))
                )
        elif outline:
            parts.append(
                "\n(outline left out to fit the cap; it has %d "
                "top-level lines)\n" % len(outline)
            )
        else:
            parts.append(
                "\n(no top-level function, class, export, "
                "module.exports or def lines found)\n"
            )
        if candidates:
            label = (
                "\nWindows (15 lines each side of identifier "
                "matches, merged when they overlap):\n"
            )
        else:
            label = (
                "\nNo identifier from the spec or failing test names "
                "matches a line in this file, so the start of the "
                "file is shown instead:\n"
            )
        parts.append(label)
        if selected_windows:
            ordered = sorted(
                selected_windows, key=lambda w: w["start"]
            )
            parts.append(
                "\n````\n%s\n````\n"
                % "\n...\n".join(
                    _window_text(lines, w, width) for w in ordered
                )
            )
        else:
            parts.append("\n(no windows fit the cap)\n")
        if extra_windows:
            ordered = _merged_intervals(extra_windows)
            parts.append(
                "\nExtra context to fill the remaining budget "
                "(file order, not identifier matches):\n"
            )
            parts.append(
                "\n````\n%s\n````\n"
                % "\n...\n".join(
                    _window_text(lines, w, width) for w in ordered
                )
            )
        return "".join(parts)

    # First pass with estimated sizes: outline gets up to about 45
    # percent of the content room when there are windows to show, so
    # a huge outline can't starve the windows (or the other way).
    reserve = 460
    content_room = max(0, budget - reserve)
    outline_sizes = {
        entry: len(numbered([entry], width=width,
                             limit=MAX_OUTLINE_LINE)) + 1
        for entry in outline
    }
    outline_total = sum(outline_sizes.values())
    if candidates:
        outline_room = min(
            outline_total, max(int(content_room * 0.45), 0)
        )
    else:
        outline_room = min(outline_total, int(content_room * 0.8))
    selected_outline = []
    used = 0
    for entry in outline_by_priority:
        size = outline_sizes[entry]
        if used + size <= outline_room:
            selected_outline.append(entry)
            used += size
    window_room = max(0, content_room - used)

    def partial_window(window, room):
        """Shrink a window around its best line until it fits room."""
        best = dict(window)
        # A merged window can span far more than 31 lines, so the
        # radius search starts wide and narrows to the best line.
        radius = max(
            WINDOW_RADIUS,
            window["best"] - window["start"],
            window["end"] - window["best"] - 1,
        )
        while radius > 0:
            best["start"] = max(0, best["best"] - radius)
            best["end"] = min(total_lines, best["best"] + radius + 1)
            if len(_window_text(lines, best, width)) + 5 <= room:
                return best
            radius = radius // 2 if radius > 16 else radius - 1
        best["start"] = best["best"]
        best["end"] = best["best"] + 1
        return best

    selected_windows = []
    used = 0
    for window in candidates:
        size = len(_window_text(lines, window, width)) + 5
        if used + size <= window_room:
            selected_windows.append(window)
            used += size
        elif window_room - used >= 400:
            # A high-hit window that won't fit whole still beats a
            # low-hit window that would: show its best lines as a
            # partial window filling the room that's left.
            selected_windows.append(
                partial_window(window, window_room - used)
            )
            break
    if candidates and not selected_windows and window_room > 40:
        # Even a partial needs some room; with very little, the best
        # single line is still better than no window at all.
        selected_windows.append(
            partial_window(candidates[0], window_room)
        )
    if not candidates and total_lines:
        # No identifier matches anywhere: show the start of the file
        # (imports and setup usually live there) within the room.
        end = min(total_lines, 2 * WINDOW_RADIUS + 1)
        fallback = {
            "start": 0, "end": end, "matched": set(),
            "line_hits": 0, "hit_lines": 0, "best": 0, "best_hits": 0,
            "score": (0, 0, 0), "rank": len(candidates),
        }
        while end > 1 and len(
            _window_text(lines, fallback, width)
        ) + 5 > window_room:
            end -= 1
            fallback["end"] = end
        if window_room > 40:
            selected_windows.append(fallback)

    extra_windows = []
    body = assemble(selected_outline, selected_windows, extra_windows)

    # Drop pass: estimates can be off (the ranges note grows with
    # each window), so shrink until the real body fits. Extra
    # context goes first, then the weakest window, then the weakest
    # outline entries; a lone window shrinks before it's dropped.
    while len(body) > budget:
        if extra_windows:
            extra_windows.pop()
        elif len(selected_windows) > 1:
            weakest = max(
                selected_windows, key=lambda w: w.get("rank", 9999)
            )
            selected_windows.remove(weakest)
        elif len(selected_outline) > 3:
            weakest = max(
                selected_outline,
                key=lambda e: outline_rank[e],
            )
            selected_outline.remove(weakest)
        elif selected_windows and (
            selected_windows[0]["end"] - selected_windows[0]["start"] > 1
        ):
            window = dict(selected_windows[0])
            if window["start"] < window["best"]:
                window["start"] += 1
            if window["end"] > window["best"] + 1:
                window["end"] -= 1
            selected_windows[0] = window
        elif selected_outline:
            weakest = max(
                selected_outline,
                key=lambda e: outline_rank[e],
            )
            selected_outline.remove(weakest)
        elif selected_windows:
            selected_windows.pop()
        else:
            break
        body = assemble(selected_outline, selected_windows, extra_windows)

    # Fill pass: spend leftover budget on the next windows in hit
    # order, then more outline, checking the real assembled length
    # each time so we never overshoot.
    while True:
        added = False
        selected_ranks = {w.get("rank") for w in selected_windows}
        for window in candidates:
            if window["rank"] in selected_ranks:
                continue
            trial = assemble(
                selected_outline,
                selected_windows + [window],
                extra_windows,
            )
            if len(trial) <= budget:
                selected_windows.append(window)
                body = trial
                added = True
                break
        if added:
            continue
        for entry in outline_by_priority:
            if entry in selected_outline:
                continue
            trial = assemble(
                selected_outline + [entry],
                selected_windows,
                extra_windows,
            )
            if len(trial) <= budget:
                selected_outline.append(entry)
                body = trial
                added = True
                break
        if not added:
            break

    # Extra context: only once every hit window and outline entry
    # that fits is in, fill what's left with uncovered file ranges
    # in order, so a small excess doesn't cost most of the file.
    while budget - len(body) > 250:
        covered = sorted(
            (w["start"], w["end"])
            for w in selected_windows + extra_windows
        )
        uncovered = []
        cursor = 0
        for start, end in covered:
            if start > cursor:
                uncovered.append((cursor, start))
            cursor = max(cursor, end)
        if cursor < total_lines:
            uncovered.append((cursor, total_lines))
        if not uncovered:
            break
        start, end = uncovered[0]
        chunk_lines = min(2 * WINDOW_RADIUS + 1, end - start)
        placed = False
        while chunk_lines >= 1:
            chunk = {
                "start": start, "end": start + chunk_lines,
                "matched": set(), "line_hits": 0, "hit_lines": 0,
                "best": start, "best_hits": 0, "score": (0, 0, 0),
            }
            trial = assemble(
                selected_outline, selected_windows,
                extra_windows + [chunk],
            )
            if len(trial) <= budget:
                extra_windows.append(chunk)
                body = trial
                placed = True
                break
            chunk_lines //= 2
        if not placed:
            break

    if len(body) > budget:
        # Shouldn't happen after the drop pass, but the cap is a hard
        # promise, so truncate rather than exceed it.
        body = body[:budget]
    return body


def _edit_info(repo, rel):
    """Describe one edit file: kind, lines, and its full section body.

    A missing or binary file isn't an error, it's a clear line in the
    pack. Only real content sections can be shrunk under the cap,
    because shrinking a one-line warning wouldn't save anything.
    """
    heading = "### `%s`\n" % rel
    repo_abs = os.path.abspath(repo)
    # A path that escapes the repo isn't ours to read.
    full = os.path.normpath(os.path.join(repo_abs, rel))
    if os.path.commonpath([full, repo_abs]) != repo_abs:
        return {
            "rel": rel, "kind": "note", "lines": [], "shrunk": False,
            "body": heading + "\nMISSING: `%s` is outside the repo, "
            "so it isn't included.\n" % rel,
        }
    if not os.path.isfile(full):
        return {
            "rel": rel, "kind": "note", "lines": [], "shrunk": False,
            "body": heading + "\nMISSING: `%s` does not exist in the "
            "repo.\n" % rel,
        }
    text = read_text(full)
    if text is None:
        return {
            "rel": rel, "kind": "note", "lines": [], "shrunk": False,
            "body": heading + "\nSKIPPED: `%s` is binary, so it isn't "
            "included.\n" % rel,
        }
    lines = text.splitlines()
    body = heading + "\n````\n" + numbered(
        list(enumerate(lines, start=1))
    ) + "\n````\n"
    return {
        "rel": rel, "kind": "content", "lines": lines,
        "shrunk": False, "body": body,
    }


def edit_section(repo, rel):
    """Build one edit-file section, returning (rel, body, is_content)."""
    info = _edit_info(repo, rel)
    return rel, info["body"], info["kind"] == "content"


def _edit_stem(rel):
    """Return an edit file's base name without its last extension."""
    base = rel.replace("\\", "/").rsplit("/", 1)[-1]
    if "." in base and not base.startswith("."):
        return base.rsplit(".", 1)[0]
    return base


def _points_at_edit_file(test_rel, test_lines, edit_rel):
    """Say whether a test file's name or imports point at an edit file.

    Name: repository.test.js, test_repository.py and friends carry
    the edit file's stem as a name token. Imports: an import/require
    line naming the stem as a path component, or the edit path
    without its extension (src/repository or src.repository).
    """
    stem = _edit_stem(edit_rel).lower()
    base = test_rel.replace(os.sep, "/").rsplit("/", 1)[-1].lower()
    tokens = [t for t in re.split(r"[^a-z0-9]+", base) if t]
    if stem in tokens or base.startswith(stem + "."):
        return True
    edit_no_ext = edit_rel.replace("\\", "/")
    if "." in edit_no_ext.rsplit("/", 1)[-1]:
        edit_no_ext = edit_no_ext.rsplit(".", 1)[0]
    stem_re = re.compile(
        r"(?<![A-Za-z0-9_])" + re.escape(stem) + r"(?![A-Za-z0-9_])",
        re.IGNORECASE,
    )
    for line in test_lines:
        stripped = line.strip()
        is_import = (
            stripped.startswith(("import ", "import(", "from "))
            or "require(" in line
            or "import(" in line
        )
        if not is_import:
            continue
        if stem_re.search(line):
            return True
        if edit_no_ext and (
            edit_no_ext in line
            or edit_no_ext.replace("/", ".") in line
        ):
            return True
    return False


def qualifying_style_files(repo, edit_files):
    """List existing test files that point at an edit file.

    Returns [(rel_path, lines)] in sorted order. Binary test files
    and the edit files themselves are skipped. These are the files
    whose first lines show the test style when a failing test name
    doesn't exist yet.
    """
    edit_set = {rel.replace("\\", "/") for rel in edit_files}
    found = []
    for rel in iter_test_files(repo):
        if rel.replace(os.sep, "/") in edit_set:
            continue
        text = read_text(os.path.join(repo, rel))
        if text is None:
            continue
        lines = text.splitlines()
        if any(
            _points_at_edit_file(rel, lines, edit_rel)
            for edit_rel in edit_files
        ):
            found.append((rel, lines))
    return found


def tests_section(repo, test_names, edit_files=None, style_files=None,
                  hits=None, style_lines=STYLE_LINES,
                  found_context_lines=CONTEXT_LINES):
    """Build the failing-tests section.

    If a name doesn't show up in any test file we say NOT FOUND
    rather than leaving a silent gap the reader can't tell from a
    bug, and we list the existing test files whose name or imports
    point at an edit file, with their first lines, so the test style
    is still visible. The excerpt is shown once even when several
    names are NOT FOUND; later names list the same files and point
    back at the excerpt above. style_lines=0 lists the files without
    excerpts (cut to fit the cap), and found_context_lines trims the
    context around a found test without dropping its location.
    """
    if edit_files is None:
        edit_files = []
    if hits is None:
        hits = {name: find_test(repo, name) for name in test_names}
    if style_files is None:
        if edit_files and any(hits[name] is None for name in test_names):
            style_files = qualifying_style_files(repo, edit_files)
        else:
            style_files = []
    parts = ["## Tests that fail now and must pass\n"]
    if not test_names:
        parts.append("\nNo failing tests were listed in the spec.\n")
    excerpts_shown = set()
    for name in test_names:
        parts.append("\n### `%s`\n" % name)
        hit = hits[name]
        if hit is not None:
            rel, line_number, context = hit
            if found_context_lines <= 0:
                parts.append(
                    "\nFound in `%s` at line %d. (Context cut to fit "
                    "the cap.)\n"
                    % (rel.replace(os.sep, "/"), line_number)
                )
            else:
                if len(context) > found_context_lines:
                    match_at = next(
                        i for i, (number, _text) in enumerate(context)
                        if number == line_number
                    )
                    start = max(
                        0, match_at - found_context_lines // 2
                    )
                    start = min(
                        start, len(context) - found_context_lines
                    )
                    context = context[
                        start:start + found_context_lines
                    ]
                parts.append(
                    "\nFound in `%s` at line %d:\n\n````\n%s\n````\n"
                    % (
                        rel.replace(os.sep, "/"),
                        line_number,
                        numbered(context),
                    )
                )
            continue
        parts.append(
            "\nNOT FOUND: `%s` does not appear in any test file.\n"
            % name
        )
        if not style_files:
            parts.append(
                "\nNo existing test file name or import points at an "
                "edit file, so no test-style excerpt is shown.\n"
            )
            continue
        if style_lines <= 0 or all(
            rel in excerpts_shown for rel, _lines in style_files
        ):
            # Names only, on one line: relisting every file as its
            # own bullet under every NOT FOUND name would eat the
            # cap that the edit file needs.
            if excerpts_shown:
                note = "excerpt shown above"
            else:
                note = "excerpts cut to fit the cap"
            parts.append(
                "\nExisting test files that point at an edit file "
                "(test style; the name above is still NOT FOUND): "
                "%s (%s).\n"
                % (
                    ", ".join(
                        "`%s`" % rel.replace(os.sep, "/")
                        for rel, _lines in style_files
                    ),
                    note,
                )
            )
            continue
        parts.append(
            "\nExisting test files that point at an edit file (test "
            "style; the name above is still NOT FOUND):\n"
        )
        for rel, lines in style_files:
            rel_text = rel.replace(os.sep, "/")
            if rel in excerpts_shown:
                parts.append(
                    "\n- `%s` (excerpt shown above)\n" % rel_text
                )
            else:
                shown = lines[:style_lines]
                excerpts_shown.add(rel)
                parts.append(
                    "\n- `%s` (first %d lines):\n\n````\n%s\n````\n"
                    % (
                        rel_text,
                        len(shown),
                        numbered(
                            list(enumerate(shown, start=1)),
                            limit=MAX_DISPLAY_LINE,
                        ),
                    )
                )
    return "".join(parts)


def _tree_text(tree_lines, variant):
    """Render the folder tree whole, trimmed, or cut whole."""
    if variant == "cut":
        return (
            "## Folder tree (depth 2)\n\n"
            "(folder tree cut whole to fit the cap.)\n"
        )
    if variant == "trimmed" and len(tree_lines) > 13:
        shown = tree_lines[:12]
        return (
            "## Folder tree (depth 2)\n\n````text\n%s\n"
            "... tree trimmed to fit the cap ...\n````\n"
            % "\n".join(shown)
        )
    return "## Folder tree (depth 2)\n\n````text\n%s\n````\n" % "\n".join(
        tree_lines
    )


def build_pack(repo, spec_text, max_chars=DEFAULT_MAX_CHARS):
    """Assemble the whole pack, shrinking edit files to fit the cap.

    Order of sacrifices: non-edit content (tree, test-style
    excerpts) is cut whole first, but only when that alone lets the
    edit files stay whole; cutting it when the edit file still won't
    fit would lose both, so then it's restored and the largest edit
    file goes into big-file mode instead. Edit files are never
    dropped whole. Test locations aren't cut; only as a last resort
    is found-test context trimmed, and only for an absurdly small cap
    is the pack hard-truncated, so the result never exceeds the cap.
    """
    edit_files, test_names = parse_spec(spec_text)
    identifiers = extract_identifiers(spec_text, test_names)
    header = "# Context pack\n"
    tree_lines = build_tree(repo)
    sections = [_edit_info(repo, rel) for rel in edit_files]
    hits = {name: find_test(repo, name) for name in test_names}
    if edit_files and any(hits[name] is None for name in test_names):
        style_files = qualifying_style_files(repo, edit_files)
    else:
        style_files = []

    def make_tests(style_lines=STYLE_LINES,
                   found_context_lines=CONTEXT_LINES):
        return tests_section(
            repo, test_names, edit_files=edit_files,
            style_files=style_files, hits=hits,
            style_lines=style_lines,
            found_context_lines=found_context_lines,
        )

    def assemble(tree_variant, tests_text, cut_notes):
        parts = [header]
        if cut_notes:
            parts.append(
                "\n## Cut to fit the %d character cap\n" % max_chars
            )
            parts.extend(cut_notes)
        parts.append("\n" + _tree_text(tree_lines, tree_variant))
        parts.append("\n## Files to edit\n")
        if not sections:
            parts.append("\nNo files to edit were listed in the spec.\n")
        for section in sections:
            parts.append("\n" + section["body"])
        parts.append("\n" + tests_text)
        return "".join(parts)

    full_tests = make_tests()
    pack = assemble("full", full_tests, [])
    if len(pack) <= max_chars:
        return pack

    # Non-edit content cut whole before any edit file is shrunk, if
    # that alone is enough. The tree goes before the test-style
    # excerpts, because the excerpts are the only test context a
    # NOT FOUND name gets.
    trials = [
        ("cut", full_tests, [
            "\n- Cut the folder tree (non-edit content) whole so the "
            "edit files can stay whole.\n",
        ]),
        ("full", make_tests(style_lines=0), [
            "\n- Cut the test-style excerpts (non-edit content) whole "
            "so the edit files can stay whole.\n",
        ]),
        ("cut", make_tests(style_lines=0), [
            "\n- Cut the folder tree and the test-style excerpts "
            "(non-edit content) whole so the edit files can stay "
            "whole.\n",
        ]),
    ]
    for tree_variant, tests_text, notes in trials:
        trial = assemble(tree_variant, tests_text, notes)
        if len(trial) <= max_chars:
            return trial

    def stage_notes(style_lines, tree_variant, found_lines):
        """Cut notes describing one non-edit degradation stage."""
        notes = []
        if style_files and style_lines == 0:
            notes.append(
                "\n- Cut the test-style excerpts whole to fit the "
                "cap.\n"
            )
        elif style_files and style_lines < STYLE_LINES:
            notes.append(
                "\n- Trimmed the test-style excerpts to the first %d "
                "lines to fit the cap.\n" % style_lines
            )
        if tree_variant == "trimmed":
            notes.append("\n- Trimmed the folder tree to fit the cap.\n")
        elif tree_variant == "cut":
            notes.append(
                "\n- Cut the folder tree whole to fit the cap.\n"
            )
        if found_lines == 0:
            notes.append(
                "\n- Cut found-test context whole to fit the cap; "
                "test locations are still shown.\n"
            )
        elif found_lines < CONTEXT_LINES:
            notes.append(
                "\n- Trimmed found-test context to %d lines around "
                "each match to fit the cap.\n" % found_lines
            )
        return notes

    # Non-edit degradation stages, partial before whole, found-test
    # context last (its location line always stays).
    stages = [
        (15, "full", CONTEXT_LINES),
        (5, "full", CONTEXT_LINES),
        (0, "full", CONTEXT_LINES),
        (0, "trimmed", CONTEXT_LINES),
        (0, "cut", CONTEXT_LINES),
        (0, "cut", 7),
        (0, "cut", 3),
        (0, "cut", 0),
    ]

    # Reserve a fair share of the cap for the edit files. Without
    # this, many test-style excerpts could starve the one file that
    # must change down to a stub, so non-edit content degrades first
    # until it leaves the edit files at least about 45 percent.
    tree_variant, tests_text, notes = "full", full_tests, []
    sections_len = sum(len(s["body"]) + 1 for s in sections)
    fixed_budget = max(1200, int(max_chars * 0.55))
    if any(s["kind"] == "content" for s in sections):
        fixed = len(assemble(tree_variant, tests_text, notes))
        fixed -= sections_len
        if fixed > fixed_budget:
            for style_lines, variant, found_lines in stages:
                candidate_tests = make_tests(
                    style_lines=style_lines,
                    found_context_lines=found_lines,
                )
                candidate_notes = stage_notes(
                    style_lines, variant, found_lines
                )
                fixed = len(
                    assemble(variant, candidate_tests, candidate_notes)
                ) - sections_len
                tree_variant = variant
                tests_text = candidate_tests
                notes = candidate_notes
                if fixed <= fixed_budget:
                    break

    def expand_shrunk(tree_variant, tests_text, notes):
        """Re-expand shrunk edit sections into any slack in the cap.

        Degrading non-edit content can free room after an edit
        section was already shrunk to fit; the edit file gets that
        room back instead of the pack ending underfilled.
        """
        nonlocal pack
        for _round in range(4):
            slack = max_chars - len(pack)
            shrunk = [
                s for s in sections
                if s["kind"] == "content" and s["shrunk"]
            ]
            if slack <= 200 or not shrunk:
                return
            share = slack // len(shrunk)
            if share <= 0:
                return
            grew = False
            for section in shrunk:
                new_body = shrunk_edit_section(
                    section["rel"], section["lines"], identifiers,
                    len(section["body"]) + share,
                )
                if len(new_body) > len(section["body"]):
                    section["body"] = new_body
                    grew = True
            pack = assemble(tree_variant, tests_text, notes)
            if not grew or len(pack) > max_chars:
                return

    # Shrink edit files, largest first, each to exactly the room the
    # excess demands. With several edit files, don't crush the first
    # one below a useful size while another is still whole.
    pack = assemble(tree_variant, tests_text, notes)
    while len(pack) > max_chars:
        whole = [
            s for s in sections
            if s["kind"] == "content" and not s["shrunk"]
        ]
        if not whole:
            break
        largest = max(whole, key=lambda s: len(s["body"]))
        excess = len(pack) - max_chars
        target = len(largest["body"]) - excess
        if len(whole) > 1:
            target = max(target, min(1500, len(largest["body"]) - 1))
        target = max(target, 240)
        largest["body"] = shrunk_edit_section(
            largest["rel"], largest["lines"], identifiers, target
        )
        largest["shrunk"] = True
        pack = assemble(tree_variant, tests_text, notes)

    def shrink_further(floor, tree_variant, tests_text, notes):
        """Shrink already-shrunk edit sections toward floor chars."""
        nonlocal pack
        while len(pack) > max_chars:
            shrunk = [
                s for s in sections
                if s["kind"] == "content" and s["shrunk"]
                and len(s["body"]) > floor
            ]
            if not shrunk:
                return
            largest = max(shrunk, key=lambda s: len(s["body"]))
            excess = len(pack) - max_chars
            target = max(floor, len(largest["body"]) - excess)
            if target >= len(largest["body"]):
                target = len(largest["body"]) - 20
            new_body = shrunk_edit_section(
                largest["rel"], largest["lines"], identifiers, target
            )
            if len(new_body) >= len(largest["body"]):
                return
            largest["body"] = new_body
            pack = assemble(tree_variant, tests_text, notes)

    shrink_further(240, tree_variant, tests_text, notes)
    if len(pack) <= max_chars:
        expand_shrunk(tree_variant, tests_text, notes)
        return pack

    # Still over with edit files already shrunk as far as is useful:
    # degrade non-edit content further, stage by stage.
    for style_lines, variant, found_lines in stages:
        stage_tests = make_tests(
            style_lines=style_lines,
            found_context_lines=found_lines,
        )
        stage_cut_notes = stage_notes(
            style_lines, variant, found_lines
        )
        pack = assemble(variant, stage_tests, stage_cut_notes)
        if len(pack) <= max_chars:
            expand_shrunk(variant, stage_tests, stage_cut_notes)
            return pack

    # Absurdly small cap: shrink edit sections to their minimum and
    # drop the cut notes, then hard-truncate as the last resort so
    # the cap promise still holds.
    minimal_tests = make_tests(style_lines=0, found_context_lines=0)
    pack = assemble("cut", minimal_tests, [])
    shrink_further(120, "cut", minimal_tests, [])
    pack = assemble("cut", minimal_tests, [])
    if len(pack) > max_chars:
        marker = "\n... [pack truncated to fit the cap]\n"
        if max_chars >= len(marker):
            pack = pack[:max_chars - len(marker)] + marker
        else:
            pack = pack[:max_chars]
    return pack


def main(argv=None):
    """Run the command line tool and return an exit code.

    Usage: context_pack.py REPO SPEC [--out PATH] [--max-chars N]
    The pack doesn't print to stdout, since it isn't meant to be read
    in a terminal; we print where it went and how big it is instead.
    """
    parser = argparse.ArgumentParser(
        description="Build a markdown context pack from a repo and a spec."
    )
    parser.add_argument("repo", help="path to the repo folder")
    parser.add_argument("spec", help="path to the spec text file")
    parser.add_argument(
        "--out", default="context_pack.md", help="where to write the pack"
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help="character cap for the pack (default %(default)s)",
    )
    args = parser.parse_args(argv)
    if args.max_chars <= 0:
        parser.error("--max-chars must be positive")
    if not os.path.isdir(args.repo):
        parser.error("repo folder does not exist: %s" % args.repo)
    spec_text = read_text(args.spec)
    if spec_text is None:
        parser.error("spec file is missing or isn't text: %s" % args.spec)
    pack = build_pack(args.repo, spec_text, max_chars=args.max_chars)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(pack)
    print("Wrote %s (%d chars, cap %d)" % (args.out, len(pack), args.max_chars))
    return 0


if __name__ == "__main__":
    sys.exit(main())
