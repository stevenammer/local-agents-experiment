"""Check a browser step from two HTML snapshots, without a model.

It's deliberately boring: parse the before and after HTML, run the
checks the caller asked for (or a default for the action kind), and
print VERIFIED, NOT_VERIFIED, or UNKNOWN. UNKNOWN means the snapshots
don't contain enough evidence to tell, and it's the only outcome that
should ever need a model to look closer.

Inputs don't come from a live browser. They're a before HTML string,
an after HTML string, and an action dict like
{"kind": "click", "target": "#save"} or
{"kind": "fill", "target": "Email", "value": "mira@example.test"}.
An optional "expect" list names the checks. Each entry is either a
string such as "url_changed" or "text_appears:Welcome back", or a dict
such as {"check": "text_gone", "text": "Loading"} or
{"check": "field_value", "target": "#email", "value": "a@example.test"}.
Supported checks are url_changed, text_appears, text_gone,
field_value, element_appears, and visible_change. If "expect" isn't
given (or it's empty), fill defaults to field_value, navigate defaults
to url_changed, and click defaults to visible_change.

Static HTML doesn't carry the browser's current URL, so url_changed
needs a URL from somewhere. We look, in order, at before_url and
after_url on the action, then at a data-url or data-current-url
attribute on the html or body element, a "url: ..." HTML comment, a
canonical link, and an og:url meta tag. A base element doesn't count
because it isn't the page URL. If either side has no URL, the check
is UNKNOWN rather than a guess. If a navigate target or value looks
like a URL or path and the after URL is known, we also check that the
after URL matches that destination.

Targets are selector-ish, not full CSS. We support #id, .class, tag,
tag#id, tag.class, [name=email], input[name="email"], and the
text=, label=, and placeholder= prefixes. Anything else is treated
as plain text and matched, case-insensitively, against an element's
id, name, aria-label, placeholder, title, alt text, label text,
button value, or visible text, with exact matches preferred over
substring matches. Complex selectors such as "div > span:nth-child(2)"
or XPath aren't supported and come back UNKNOWN, because pretending
to evaluate them from static HTML wouldn't be honest.

Visibility is also a static approximation. We treat script, style,
head, template, and title content as invisible, and we honour the
hidden attribute, aria-hidden="true", type="hidden", and inline
display:none or visibility:hidden styles. We can't run JavaScript,
read layout, or see inside a canvas, iframe, or shadow root, so a
page with no visible text and no labelled controls is "opaque":
absence of evidence there is UNKNOWN, not NOT_VERIFIED.

Sensitive field values are never printed. Password, card, and
one-time-code fields are reported only as SET or EMPTY, in details,
in the string form, and in to_dict output. That includes the expected
value, because echoing what the caller expected would leak it too.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

VERIFIED = "VERIFIED"
NOT_VERIFIED = "NOT_VERIFIED"
UNKNOWN = "UNKNOWN"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
HIDDEN_TAGS = {"script", "style", "head", "template", "noscript", "title"}
FIELD_TAGS = {"input", "textarea", "select"}
KNOWN_TAGS = {
    "a", "article", "aside", "button", "div", "fieldset", "footer",
    "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "img",
    "input", "label", "li", "main", "nav", "option", "p", "section",
    "select", "span", "table", "td", "textarea", "th", "tr", "ul",
}
SENSITIVE_AUTOCOMPLETE = {
    "current-password", "new-password", "one-time-code",
    "cc-number", "cc-csc", "cc-exp", "cc-exp-month", "cc-exp-year",
}
# Word-ish boundaries matter here: we don't want "shipping" to read as
# a PIN field just because it contains those letters.
SENSITIVE_RE = re.compile(
    r"(password|passwd|one[-_ ]?time|verification[-_ ]?code|"
    r"security[-_ ]?code|credit[-_ ]?card|debit[-_ ]?card|"
    r"card[-_ ]?number|cc[-_]number|\botp\b|\bcvv\b|\bcvc\b|"
    r"\bpin\b|\bcard\b)",
    re.IGNORECASE,
)
CHECK_ALIASES = {
    "url_change": "url_changed",
    "urlchanged": "url_changed",
    "text_appear": "text_appears",
    "text_disappears": "text_gone",
    "text_disappear": "text_gone",
    "field_equals": "field_value",
    "element_appear": "element_appears",
    "any_visible_change": "visible_change",
    "visible_changes": "visible_change",
}


def _norm(text):
    """Collapse whitespace and casefold, because snapshots aren't tidy."""
    return " ".join(str(text or "").split()).casefold()


def _display_text(text):
    """Collapse whitespace but keep case, since output shouldn't shout."""
    return " ".join(str(text or "").split())


@dataclass
class Node:
    """One parsed element; we don't need a real DOM for this job."""

    tag: str
    attrs: dict
    children: list
    parent: object = None


class _Parser(HTMLParser):
    """Build a small element tree; it's enough for static checks."""

    def __init__(self):
        """Set up the tree; comments are kept because URLs hide there."""
        super().__init__(convert_charrefs=True)
        self.root = Node("[root]", {}, [])
        self.stack = [self.root]
        self.comments = []

    def _add(self, tag, attrs):
        """Add an element, keeping the first of any duplicate attrs."""
        clean = {}
        for key, value in attrs:
            clean.setdefault(key.lower(), "" if value is None else value)
        node = Node(tag.lower(), clean, [], self.stack[-1])
        self.stack[-1].children.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        """Open an element unless it's a void tag that can't nest."""
        node = self._add(tag, attrs)
        if node.tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        """Add a self-closing element without pushing it on the stack."""
        self._add(tag, attrs)

    def handle_endtag(self, tag):
        """Close the nearest matching element; stray closers don't hurt."""
        tag = tag.lower()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        """Keep text as a child string so ordering isn't lost."""
        if data:
            self.stack[-1].children.append(data)

    def handle_comment(self, data):
        """Remember comments, since a snapshot may stash its URL there."""
        self.comments.append(data.strip())


def _walk(node):
    """Yield elements depth-first; text nodes aren't yielded here."""
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from _walk(child)


def _text_of(node):
    """Return all descendant text, whether it's visible or not."""
    parts = []
    for child in node.children:
        if isinstance(child, str):
            parts.append(child)
        else:
            parts.append(_text_of(child))
    return " ".join(parts)


class Page:
    """A parsed snapshot with the facts checks need, and nothing more."""

    def __init__(self, html):
        """Parse once, then derive URL, visible text, and opacity."""
        parser = _Parser()
        parser.feed(html or "")
        parser.close()
        self.root = parser.root
        self.comments = parser.comments
        self.elements = list(_walk(self.root))
        self.url = self._extract_url()
        self.visible_text = self._visible_text()
        self.signature = self._signature()
        self.opaque = self._is_opaque()

    def is_visible(self, node):
        """Say whether static HTML suggests a reader could see it.

        We can't know real layout, so this only honours the signals
        that are actually in the markup.
        """
        current = node
        while current is not None and current.tag != "[root]":
            attrs = current.attrs
            style = _norm(attrs.get("style", "")).replace(" ", "")
            if current.tag in HIDDEN_TAGS:
                return False
            if "hidden" in attrs or _norm(attrs.get("aria-hidden")) == "true":
                return False
            if "display:none" in style or "visibility:hidden" in style:
                return False
            if current.tag == "input" and _norm(attrs.get("type")) == "hidden":
                return False
            current = current.parent
        return True

    def _extract_url(self):
        """Find the snapshot URL if one's recorded; otherwise None.

        We don't guess from links on the page, because a link to
        somewhere else isn't evidence of where the browser was.
        """
        for node in self.elements:
            if node.tag in ("html", "body"):
                for key in ("data-url", "data-current-url"):
                    if node.attrs.get(key):
                        return node.attrs[key].strip()
        for comment in self.comments:
            match = re.match(r"(?:current[-_ ]?)?url\s*:\s*(\S+)", comment, re.I)
            if match:
                return match.group(1).strip()
        for node in self.elements:
            if node.tag == "link" and "canonical" in _norm(node.attrs.get("rel")):
                if node.attrs.get("href"):
                    return node.attrs["href"].strip()
        for node in self.elements:
            if node.tag == "meta" and _norm(node.attrs.get("property")) == "og:url":
                if node.attrs.get("content"):
                    return node.attrs["content"].strip()
        return None

    def _visible_text(self):
        """Collect visible text plus labels a reader would also see.

        Alt text, aria-labels, placeholders, and titles count because
        they're how icon buttons and images announce themselves. Field
        values don't count here; they aren't page text, and sensitive
        ones mustn't leak into any comparison we might describe.
        """
        parts = []

        def visit(node):
            """Walk visible subtrees only, so hidden text can't pass."""
            for child in node.children:
                if isinstance(child, str):
                    if node.tag not in HIDDEN_TAGS and self.is_visible(node):
                        parts.append(child)
                elif self.is_visible(child):
                    for key in ("alt", "aria-label", "placeholder", "title"):
                        if child.attrs.get(key):
                            parts.append(child.attrs[key])
                    if child.tag not in ("textarea", "select"):
                        visit(child)

        visit(self.root)
        return _norm(" ".join(parts))

    def label_text_for(self, node):
        """Return the label text for a field, if one can be found.

        We check label elements pointing at the field's id and any
        label wrapping it. If there's no label, we return an empty
        string rather than inventing one.
        """
        node_id = node.attrs.get("id")
        if node_id:
            for other in self.elements:
                if other.tag == "label" and other.attrs.get("for") == node_id:
                    return _display_text(_text_of(other))
        current = node.parent
        while current is not None:
            if current.tag == "label":
                return _display_text(_text_of(current))
            current = current.parent
        return ""

    def field_value(self, node):
        """Read a field's static value the way a browser would start.

        A select with no selected option shows its first option, and
        a checkbox is reported as true or false. Textarea text is
        stripped because snapshot indentation isn't part of the value.
        """
        if node.tag == "textarea":
            return _text_of(node).strip()
        if node.tag == "select":
            options = [n for n in _walk(node) if n.tag == "option"]
            chosen = None
            for option in options:
                if "selected" in option.attrs:
                    chosen = option
                    break
            if chosen is None and options:
                chosen = options[0]
            if chosen is None:
                return ""
            return chosen.attrs.get("value", _display_text(_text_of(chosen)))
        if node.tag == "input":
            kind = _norm(node.attrs.get("type") or "text")
            if kind in ("checkbox", "radio"):
                return "true" if "checked" in node.attrs else "false"
            return node.attrs.get("value", "")
        return _display_text(_text_of(node))

    def is_sensitive(self, node, target_hint=""):
        """Say whether a field's value mustn't ever be printed.

        Type, autocomplete, name, id, label, placeholder, and the
        caller's own target text all count, because any of them can
        reveal that this is a password, card, or one-time-code field
        even when the others don't.
        """
        if node is not None:
            if _norm(node.attrs.get("type")) == "password":
                return True
            tokens = set(_norm(node.attrs.get("autocomplete")).split())
            if tokens & SENSITIVE_AUTOCOMPLETE:
                return True
            haystack = " ".join(
                str(node.attrs.get(key, ""))
                for key in ("name", "id", "aria-label", "placeholder", "title")
            )
            haystack += " " + self.label_text_for(node)
            if SENSITIVE_RE.search(haystack):
                return True
        return bool(SENSITIVE_RE.search(str(target_hint or "")))

    def _field_token(self, node):
        """Make a comparison token that doesn't carry secret values.

        Sensitive fields contribute only SET or EMPTY plus length, so
        a signature can't be used to recover what was typed. We never
        print the signature, but there's no reason to store secrets.
        """
        value = self.field_value(node)
        if self.is_sensitive(node):
            return ("SET", len(value)) if value else ("EMPTY", 0)
        return value

    def _signature(self):
        """Fingerprint what's visible, for the click default check.

        It isn't a rendering, just the visible elements and text, so
        a change that's purely in script state won't register. That's
        exactly the sort of case UNKNOWN exists for, when the page
        gives us nothing visible to compare in the first place.
        """
        items = []
        for node in self.elements:
            if not self.is_visible(node) or node.tag in ("html", "body"):
                continue
            token = self._field_token(node) if node.tag in FIELD_TAGS else ""
            items.append((
                node.tag,
                node.attrs.get("id", ""),
                node.attrs.get("class", ""),
                node.attrs.get("aria-label", ""),
                node.attrs.get("placeholder", ""),
                node.attrs.get("alt", ""),
                node.attrs.get("name", ""),
                token,
            ))
        return (self.visible_text, tuple(items))

    def _is_opaque(self):
        """Say whether the page gives us nothing readable to judge.

        A canvas-only or empty snapshot isn't evidence that text or
        an element is absent, because it could be drawn rather than
        written. Pages with visible text or labelled controls aren't
        opaque, even if they also contain a canvas.
        """
        if self.visible_text:
            return False
        for node in self.elements:
            if not self.is_visible(node):
                continue
            if node.tag in FIELD_TAGS or node.tag in ("a", "button"):
                if any(node.attrs.get(k) for k in
                       ("aria-label", "placeholder", "name", "id", "value")):
                    return False
                if _norm(_text_of(node)):
                    return False
        return True


class UnsupportedTarget(Exception):
    """Raised when a target isn't one we can honestly evaluate."""


def _match_strings(page, node):
    """List the plain-text names an element answers to, if any."""
    values = [
        node.attrs.get("id", ""),
        node.attrs.get("name", ""),
        node.attrs.get("aria-label", ""),
        node.attrs.get("placeholder", ""),
        node.attrs.get("title", ""),
        node.attrs.get("alt", ""),
    ]
    if node.tag == "input" and _norm(node.attrs.get("type")) in (
            "button", "submit", "reset"):
        values.append(node.attrs.get("value", ""))
    if node.tag in FIELD_TAGS or node.tag == "label":
        values.append(page.label_text_for(node))
    values.append(_text_of(node))
    return [_norm(v) for v in values if _norm(v)]


def _plain_matches(page, text, only=None):
    """Match plain text exactly first, then by substring.

    Exact matches win because "Save" shouldn't also match "Save and
    continue" when a precise button exists. Among matches we prefer
    the smallest element, so an ancestor div doesn't shadow the
    paragraph that actually carries the text.
    """
    wanted = _norm(text)
    if not wanted:
        raise UnsupportedTarget("empty target")
    candidates = []
    for node in page.elements:
        if node.tag in ("html", "body", "head") or not page.is_visible(node):
            continue
        if only == "label" and node.tag != "label":
            continue
        if only == "placeholder":
            strings = [_norm(node.attrs.get("placeholder", ""))]
        elif only == "text":
            strings = [_norm(_text_of(node))]
        else:
            strings = _match_strings(page, node)
        if wanted in strings:
            candidates.append((0, len(_norm(_text_of(node))), node))
        elif any(wanted in item for item in strings):
            candidates.append((1, len(_norm(_text_of(node))), node))
    if not candidates:
        return []
    best_rank = min(item[0] for item in candidates)
    chosen = [item for item in candidates if item[0] == best_rank]
    chosen.sort(key=lambda item: item[1])
    return [item[2] for item in chosen]


_SELECTOR_RE = re.compile(
    r"^(?P<tag>[a-zA-Z][\w-]*)?(?P<parts>(?:[#.][\w-]+|\[[^\]]+\])*)$"
)
_ATTR_RE = re.compile(
    r"\[\s*([\w-]+)\s*(?:=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\]\s]+))\s*)?\]"
)


def _selector_matches(page, target):
    """Match the small selector subset we support, or raise.

    We don't fake full CSS. Anything outside tag, #id, .class, and
    [attr=value] pieces raises UnsupportedTarget so the caller gets
    UNKNOWN instead of a confident wrong answer.
    """
    match = _SELECTOR_RE.match(target)
    if not match or not (match.group("tag") or match.group("parts")):
        raise UnsupportedTarget(target)
    tag = _norm(match.group("tag") or "")
    parts = match.group("parts") or ""
    ids = re.findall(r"#([\w-]+)", parts)
    classes = re.findall(r"\.([\w-]+)", parts)
    attrs = []
    for attr_match in _ATTR_RE.finditer(parts):
        value = next((g for g in attr_match.groups()[1:] if g is not None), None)
        attrs.append((attr_match.group(1).lower(), value))
    results = []
    for node in page.elements:
        if not page.is_visible(node):
            continue
        if tag and node.tag != tag:
            continue
        if ids and node.attrs.get("id") not in ids:
            continue
        node_classes = set(node.attrs.get("class", "").split())
        if not set(classes).issubset(node_classes):
            continue
        if any(name not in node.attrs or
               (value is not None and node.attrs.get(name) != value)
               for name, value in attrs):
            continue
        results.append(node)
    return results


def find_elements(page, target):
    """Find visible elements for a selector-ish target.

    A single known tag name is read as a tag selector, while other
    single words are read as names or labels, because "email" almost
    never means an email element. If we can't parse the target at
    all, we raise so the check can report UNKNOWN.
    """
    if target is None or not str(target).strip():
        raise UnsupportedTarget("missing target")
    text = str(target).strip()
    lowered = text.casefold()
    for prefix in ("text=", "label=", "placeholder="):
        if lowered.startswith(prefix):
            return _plain_matches(page, text[len(prefix):], only=prefix[:-1])
    if text.startswith("//") or ">>" in text or " > " in text or \
            " + " in text or " ~ " in text or ":nth" in lowered or \
            ":first" in lowered or ":last" in lowered or "," in text:
        raise UnsupportedTarget(text)
    if text[0] in "#.[" or "[" in text:
        return _selector_matches(page, text)
    if re.fullmatch(r"[a-zA-Z][\w-]*([#.][\w-]+)+", text):
        return _selector_matches(page, text)
    if _norm(text) in KNOWN_TAGS:
        return _selector_matches(page, text)
    return _plain_matches(page, text)


def find_field(page, target):
    """Find the field a target means, following labels if needed.

    Clicking a label focuses its field in a browser, so a fill aimed
    at label text should land on the labelled control. A container
    with exactly one field inside is treated the same way. If we
    can't resolve it to a field, we return None.
    """
    matches = find_elements(page, target)
    fields = [n for n in matches
              if n.tag in FIELD_TAGS or "contenteditable" in n.attrs]
    if fields:
        return fields[0]
    for node in matches:
        if node.tag == "label" and node.attrs.get("for"):
            for other in page.elements:
                if other.attrs.get("id") == node.attrs["for"] and \
                        other.tag in FIELD_TAGS:
                    return other
        inner = [n for n in _walk(node) if n.tag in FIELD_TAGS]
        if len(inner) == 1:
            return inner[0]
    # A hidden field can't be filled by hand, but its value can still
    # be checked, so we don't pretend it isn't there.
    if isinstance(target, str) and target.strip().startswith("#"):
        wanted = target.strip()[1:]
        for node in page.elements:
            if node.tag in FIELD_TAGS and node.attrs.get("id") == wanted:
                return node
    return None


@dataclass
class CheckResult:
    """One check's outcome; detail never carries sensitive values."""

    check: str
    status: str
    detail: str

    def to_dict(self):
        """Return a plain dict, since callers shouldn't need our types."""
        return {"check": self.check, "status": self.status,
                "detail": self.detail}


@dataclass
class Result:
    """The overall verdict plus every check that produced it."""

    status: str
    checks: list

    @property
    def failing_check(self):
        """Name the first failing check, or None if there isn't one."""
        for item in self.checks:
            if item.status == NOT_VERIFIED:
                return item.check
        return None

    @property
    def unknown_check(self):
        """Name the first unknown check, or None if there isn't one."""
        for item in self.checks:
            if item.status == UNKNOWN:
                return item.check
        return None

    def to_dict(self):
        """Return a plain dict that doesn't leak sensitive values."""
        return {
            "status": self.status,
            "failing_check": self.failing_check,
            "unknown_check": self.unknown_check,
            "checks": [item.to_dict() for item in self.checks],
        }

    def __str__(self):
        """Format the verdict with the failing check up front."""
        lines = [self.status]
        if self.failing_check:
            lines.append("failing check: " + self.failing_check)
        elif self.unknown_check:
            lines.append("unknown check: " + self.unknown_check)
        for item in self.checks:
            lines.append("- %s: %s" % (item.check, item.detail))
        return "\n".join(lines)


def _looks_like_url(text):
    """Say whether a target reads as a destination, not link text."""
    if not text or not isinstance(text, str):
        return False
    text = text.strip()
    return "://" in text or text.startswith("/") or \
        bool(re.search(r"\.(html?|php|aspx?)(\?|#|$)", text))


def _safe_url(url):
    """Strip query and fragment, since URLs can carry one-time tokens."""
    if not url:
        return "(none recorded)"
    return re.split(r"[?#]", str(url), maxsplit=1)[0]


def _parse_expect_entry(entry, action):
    """Normalise one expect entry into a check dict.

    Strings and dicts are both accepted because callers won't all
    spell it the same way. Unknown check names aren't rejected here;
    they're reported as UNKNOWN later so one bad entry can't crash
    the whole verification.
    """
    if isinstance(entry, dict):
        name = entry.get("check") or entry.get("type") or \
            entry.get("kind") or entry.get("name") or ""
        name = _norm(name).replace(" ", "_").replace("-", "_")
        return {
            "check": CHECK_ALIASES.get(name, name),
            "text": entry.get("text"),
            "target": entry.get("target", entry.get("selector")),
            "value": entry.get("value", entry.get("expected",
                                   entry.get("to", entry.get("url")))),
        }
    text = str(entry).strip()
    match = re.match(r"^([a-zA-Z_][\w-]*)\s*(?::|=)?\s*(.*)$", text, re.S)
    if not match:
        return {"check": "", "text": None, "target": None, "value": None}
    name = _norm(match.group(1)).replace("-", "_")
    name = CHECK_ALIASES.get(name, name)
    rest = match.group(2).strip()
    if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in "\"'":
        rest = rest[1:-1]
    parsed = {"check": name, "text": None, "target": None, "value": None}
    if name in ("text_appears", "text_gone"):
        parsed["text"] = rest or action.get("text")
    elif name == "element_appears":
        parsed["target"] = rest or action.get("target")
    elif name == "field_value":
        if "=" in rest and " " not in rest.split("=", 1)[0]:
            parsed["target"], parsed["value"] = rest.split("=", 1)
        else:
            parsed["target"] = rest or action.get("target")
            parsed["value"] = action.get("value")
    elif name == "url_changed":
        parsed["value"] = rest or None
    return parsed


def _default_checks(action):
    """Pick the default check for an action kind, if we know it.

    Fill means the field should now hold the value, navigate means
    the URL should have changed, and click means something visible
    should have changed. An unknown kind gets no default, because
    guessing what success looks like wouldn't verify anything.
    """
    kind = _norm(action.get("kind") or action.get("type") or "")
    if kind == "fill":
        return [{"check": "field_value", "text": None,
                 "target": action.get("target"),
                 "value": action.get("value")}]
    if kind == "navigate":
        destination = action.get("url") or action.get("to_url") or \
            action.get("value") or action.get("target")
        return [{"check": "url_changed", "text": None, "target": None,
                 "value": destination if _looks_like_url(destination) else None}]
    if kind == "click":
        return [{"check": "visible_change", "text": None,
                 "target": action.get("target"), "value": None}]
    return [{"check": "", "text": None, "target": None, "value": None}]


def _check_url_changed(before, after, action, spec):
    """Check the URL changed, admitting it when no URL is recorded."""
    before_url = action.get("before_url") or action.get("url_before") or \
        action.get("from_url") or before.url
    after_url = action.get("after_url") or action.get("url_after") or \
        action.get("to_url") or after.url
    destination = spec.get("value")
    if destination and not _looks_like_url(str(destination)):
        destination = None
    if after_url and destination:
        matches = after_url == destination or \
            _safe_url(after_url).endswith(str(destination).split("?")[0])
        if not matches:
            return CheckResult(
                "url_changed", NOT_VERIFIED,
                "after URL %s doesn't match the destination %s"
                % (_safe_url(after_url), _safe_url(destination)))
        if before_url and before_url == after_url:
            return CheckResult(
                "url_changed", NOT_VERIFIED,
                "URL didn't change; it's still %s" % _safe_url(after_url))
        return CheckResult(
            "url_changed", VERIFIED,
            "after URL is %s, as expected" % _safe_url(after_url))
    if not before_url or not after_url:
        return CheckResult(
            "url_changed", UNKNOWN,
            "can't tell from static HTML; a URL isn't recorded for "
            "the %s snapshot" % ("before" if not before_url else "after"))
    if before_url == after_url:
        return CheckResult(
            "url_changed", NOT_VERIFIED,
            "URL didn't change; it's still %s" % _safe_url(after_url))
    return CheckResult(
        "url_changed", VERIFIED,
        "URL changed from %s to %s"
        % (_safe_url(before_url), _safe_url(after_url)))


def _check_text(before, after, spec, appears):
    """Check text appeared or went away, respecting opaque pages.

    Presence is always evidence. Absence only counts when the page
    isn't opaque, because drawn text wouldn't show up in the HTML.
    Text that was already there doesn't prove an appearance, and
    text that was never there doesn't prove a disappearance.
    """
    name = "text_appears" if appears else "text_gone"
    text = spec.get("text")
    label = "%s %r" % (name, _display_text(text)) if text else name
    if not text or not _norm(text):
        return CheckResult(label, UNKNOWN,
                           "can't tell; no text was given to look for")
    wanted = _norm(text)
    in_before = wanted in before.visible_text
    in_after = wanted in after.visible_text
    if appears:
        if in_after and not in_before and not before.opaque:
            return CheckResult(label, VERIFIED,
                               "text wasn't visible before and is now")
        if in_after and in_before:
            return CheckResult(label, NOT_VERIFIED,
                               "text was already visible before the step")
        if in_after and before.opaque:
            return CheckResult(
                label, UNKNOWN,
                "can't tell whether it appeared; the before page "
                "doesn't expose readable text")
        if after.opaque:
            return CheckResult(
                label, UNKNOWN,
                "can't tell; the after page doesn't expose readable text")
        return CheckResult(label, NOT_VERIFIED,
                           "text isn't visible in the after snapshot")
    if in_before and not in_after and not after.opaque:
        return CheckResult(label, VERIFIED,
                           "text was visible before and isn't now")
    if in_after:
        return CheckResult(label, NOT_VERIFIED,
                           "text is still visible in the after snapshot")
    if before.opaque or after.opaque:
        return CheckResult(
            label, UNKNOWN,
            "can't tell; a snapshot doesn't expose readable text")
    return CheckResult(
        label, NOT_VERIFIED,
        "text wasn't visible before either, so its absence proves nothing")


def _check_element_appears(before, after, spec):
    """Check a visible element appeared that wasn't visible before."""
    target = spec.get("target")
    label = "element_appears %s" % target if target else "element_appears"
    try:
        in_before = bool(find_elements(before, target))
        in_after = bool(find_elements(after, target))
    except UnsupportedTarget:
        return CheckResult(
            label, UNKNOWN,
            "can't evaluate that target from static HTML; it isn't a "
            "supported selector-ish form")
    if in_after and not in_before and not before.opaque:
        return CheckResult(label, VERIFIED,
                           "element wasn't visible before and is now")
    if in_after and in_before:
        return CheckResult(label, NOT_VERIFIED,
                           "element was already visible before the step")
    if in_after and before.opaque:
        return CheckResult(
            label, UNKNOWN,
            "can't tell whether it appeared; the before page doesn't "
            "expose readable content")
    if after.opaque:
        return CheckResult(
            label, UNKNOWN,
            "can't tell; the after page doesn't expose readable content")
    return CheckResult(label, NOT_VERIFIED,
                       "element isn't visible in the after snapshot")


def _values_match(actual, expected):
    """Compare field values, with checkbox spellings treated alike."""
    if isinstance(expected, bool):
        expected = "true" if expected else "false"
    expected_text = "" if expected is None else str(expected)
    if _norm(actual) in ("true", "false"):
        synonyms = {"true": "true", "checked": "true", "on": "true",
                    "yes": "true", "false": "false", "unchecked": "false",
                    "off": "false", "no": "false", "": "false"}
        if _norm(expected_text) in synonyms:
            return _norm(actual) == synonyms[_norm(expected_text)]
    return actual.strip() == expected_text.strip()


def _shown_value(page, node, target, value):
    """Show a value, or SET or EMPTY if it mustn't be printed."""
    if page.is_sensitive(node, target):
        return "SET" if value not in (None, "") else "EMPTY"
    text = "" if value is None else str(value)
    if len(text) > 80:
        text = text[:77] + "..."
    return repr(text)


def _check_field_value(before, after, action, spec):
    """Check a field now holds the expected value, masking secrets.

    This is a state check, so a field that already held the value
    still passes; retyping the same value is a successful fill. If
    no expected value was given we can't verify equality, so that's
    UNKNOWN rather than a weaker check the caller didn't ask for.
    """
    target = spec.get("target") or action.get("target")
    expected = spec.get("value")
    if expected is None:
        expected = action.get("value")
    label = "field_value %s" % target if target else "field_value"
    if not target:
        return CheckResult(label, UNKNOWN,
                           "can't tell; no field target was given")
    if expected is None:
        return CheckResult(
            label, UNKNOWN,
            "can't tell; no expected value was given for the field")
    try:
        node = find_field(after, target)
    except UnsupportedTarget:
        return CheckResult(
            label, UNKNOWN,
            "can't evaluate that target from static HTML; it isn't a "
            "supported selector-ish form")
    if node is None:
        if after.opaque:
            return CheckResult(
                label, UNKNOWN,
                "can't tell; the after page doesn't expose its fields")
        return CheckResult(label, NOT_VERIFIED,
                           "field isn't present in the after snapshot")
    actual = after.field_value(node)
    shown_actual = _shown_value(after, node, target, actual)
    shown_expected = _shown_value(after, node, target, expected)
    if _values_match(actual, expected):
        return CheckResult(
            label, VERIFIED,
            "field value is %s, as expected" % shown_actual)
    return CheckResult(
        label, NOT_VERIFIED,
        "field value is %s, not %s" % (shown_actual, shown_expected))


def _check_visible_change(before, after, action, spec):
    """Check something visible changed, which is the click default.

    A URL change counts too, since a click that navigates has plainly
    done something. If both pages are opaque and identical, we can't
    tell whether a canvas redrew, so that's UNKNOWN.
    """
    before_url = action.get("before_url") or before.url
    after_url = action.get("after_url") or after.url
    if before_url and after_url and before_url != after_url:
        return CheckResult("visible_change", VERIFIED,
                           "the URL changed, so the page moved on")
    if before.signature != after.signature:
        return CheckResult("visible_change", VERIFIED,
                           "visible text or elements changed")
    if before.opaque and after.opaque:
        return CheckResult(
            "visible_change", UNKNOWN,
            "can't tell; neither snapshot exposes readable content, "
            "so a drawn change wouldn't show in the HTML")
    return CheckResult("visible_change", NOT_VERIFIED,
                       "nothing visible changed between the snapshots")


def verify_step(before_html, after_html, action):
    """Verify one step from snapshots and an action dict or JSON text.

    Every check must pass for VERIFIED. Any definite failure makes
    the result NOT_VERIFIED and names that check, even if another
    check is unknown, because a known failure isn't rescued by a
    maybe. UNKNOWN only wins when nothing definitely failed.
    """
    if isinstance(action, str):
        try:
            action = json.loads(action)
        except ValueError:
            action = {}
    if not isinstance(action, dict):
        action = {}
    before = Page(before_html)
    after = Page(after_html)
    raw_expect = action.get("expect", action.get("expects",
                                                  action.get("checks")))
    if raw_expect:
        entries = raw_expect if isinstance(raw_expect, list) else [raw_expect]
        specs = [_parse_expect_entry(entry, action) for entry in entries]
    else:
        specs = _default_checks(action)
    results = []
    for spec in specs:
        name = spec.get("check") or ""
        if name == "url_changed":
            results.append(_check_url_changed(before, after, action, spec))
        elif name == "text_appears":
            results.append(_check_text(before, after, spec, appears=True))
        elif name == "text_gone":
            results.append(_check_text(before, after, spec, appears=False))
        elif name == "element_appears":
            results.append(_check_element_appears(before, after, spec))
        elif name == "field_value":
            results.append(_check_field_value(before, after, action, spec))
        elif name == "visible_change":
            results.append(_check_visible_change(before, after, action, spec))
        elif not name:
            results.append(CheckResult(
                "default", UNKNOWN,
                "can't tell what success looks like; the action kind "
                "isn't click, fill, or navigate and no expect list "
                "was given"))
        else:
            results.append(CheckResult(
                name, UNKNOWN,
                "can't run that check; it isn't one we know how to "
                "evaluate from static HTML"))
    if any(item.status == NOT_VERIFIED for item in results):
        status = NOT_VERIFIED
    elif any(item.status == UNKNOWN for item in results) or not results:
        status = UNKNOWN
    else:
        status = VERIFIED
    return Result(status, results)


def _load_action(text):
    """Load an action from a JSON file path or a JSON string.

    Both forms show up in practice, so we accept either. A path that
    doesn't exist is treated as JSON text, and if that doesn't parse
    either, the caller gets an error rather than a silent default.
    """
    if text and Path(text).is_file():
        return json.loads(Path(text).read_text(encoding="utf-8"))
    return json.loads(text)


def main(argv=None):
    """Run the command line form and return a shell exit code.

    Exit codes are 0 for VERIFIED, 1 for NOT_VERIFIED, and 2 for
    UNKNOWN, so a script doesn't have to parse the output. Unreadable
    inputs are UNKNOWN too, because we genuinely can't verify them.
    """
    parser = argparse.ArgumentParser(
        description="Verify a browser step from before and after HTML.")
    parser.add_argument("before", help="path to the before HTML snapshot")
    parser.add_argument("after", help="path to the after HTML snapshot")
    parser.add_argument("action", nargs="?",
                        help="path to an action JSON file, or JSON text")
    parser.add_argument("--action-json",
                        help="action JSON text, if it isn't a file")
    args = parser.parse_args(argv)
    try:
        before_html = Path(args.before).read_text(
            encoding="utf-8", errors="replace")
        after_html = Path(args.after).read_text(
            encoding="utf-8", errors="replace")
        action_text = args.action_json or args.action
        if not action_text:
            raise ValueError("no action JSON was given")
        action = _load_action(action_text)
    except (OSError, ValueError) as error:
        print(UNKNOWN)
        print("- input: can't verify; %s" % error)
        return 2
    result = verify_step(before_html, after_html, action)
    print(result)
    return {VERIFIED: 0, NOT_VERIFIED: 1, UNKNOWN: 2}[result.status]


if __name__ == "__main__":
    sys.exit(main())
