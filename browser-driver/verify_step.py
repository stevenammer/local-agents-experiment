"""Check a browser step from two HTML snapshots, without a model.

Run the checks the caller asked for (or a default for the action kind) and report
VERIFIED, NOT_VERIFIED, or UNKNOWN; UNKNOWN means the snapshots lack enough evidence
to tell. The action is a dict like {"kind": "click", "target": "#save"}; an optional
"expect" list names checks as strings ("url_changed", "text_appears:Welcome back") or
dicts ({"check": "text_gone", "text": "Loading"}). Supported: url_changed,
text_appears, text_gone, field_value, element_appears, visible_change. With no expect
list, fill defaults to field_value, navigate to url_changed, click to visible_change.

url_changed takes before_url and after_url from the action when present; they must
come as a pair, since only one of them is UNKNOWN and is never mixed with a snapshot
URL. Without them, a data-url or data-current-url attribute on html or body, a
"url: ..." comment, a canonical link, or an og:url meta tag supplies the URL (a base
element does not count). Comparison is exact after stripping surrounding whitespace,
so a trailing slash counts as a change; normalising could hide a real navigation. A
navigate target or value that looks like a URL or path must also match the after URL.

Targets are selector-ish, not full CSS (#id, .class, tag, [name=email], text=,
label=, placeholder= prefixes); anything else is plain text matched case-insensitively
against id, name, aria-label, placeholder, title, alt, label text, button value, or
visible text, exact matches preferred. Complex selectors and XPath are UNKNOWN.
Visibility is a static approximation; a page with no visible text and no labelled
controls is "opaque" and absence there is UNKNOWN. Sensitive values (password, card,
one-time code) are never printed, only reported as SET or EMPTY.
"""
import argparse, json, re, sys
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

VERIFIED, NOT_VERIFIED, UNKNOWN = "VERIFIED", "NOT_VERIFIED", "UNKNOWN"
VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
HIDDEN_TAGS = {"script", "style", "head", "template", "noscript", "title"}
FIELD_TAGS = {"input", "textarea", "select"}
KNOWN_TAGS = set("a article aside button div fieldset footer form h1 h2 h3 h4 h5 h6 header "
                 "img input label li main nav option p section select span table td textarea "
                 "th tr ul".split())
SENSITIVE_AUTOCOMPLETE = {"current-password", "new-password", "one-time-code",
                          "cc-number", "cc-csc", "cc-exp", "cc-exp-month", "cc-exp-year"}
# Word-ish boundaries matter: "shipping" is not a PIN field.
SENSITIVE_RE = re.compile(
    r"(password|passwd|one[-_ ]?time|verification[-_ ]?code|security[-_ ]?code|credit[-_ ]?card|"
    r"debit[-_ ]?card|card[-_ ]?number|cc[-_]number|\botp\b|\bcvv\b|\bcvc\b|\bpin\b|\bcard\b)",
    re.IGNORECASE)
CHECK_ALIASES = {"url_change": "url_changed", "urlchanged": "url_changed",
                 "text_appear": "text_appears", "text_disappears": "text_gone",
                 "text_disappear": "text_gone", "field_equals": "field_value",
                 "element_appear": "element_appears", "any_visible_change": "visible_change",
                 "visible_changes": "visible_change"}

def _norm(text):
    return " ".join(str(text or "").split()).casefold()

def _display_text(text):
    return " ".join(str(text or "").split())

class Node(NamedTuple):
    tag: str
    attrs: dict
    children: list
    parent: object = None

class _Parser(HTMLParser):
    """Build a small element tree; comments are kept for stashed URLs."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.comments = [Node("[root]", {}, [])], []
    def _add(self, tag, attrs):
        clean = {}
        for key, value in attrs:  # keep the first of any duplicate attrs
            clean.setdefault(key.lower(), "" if value is None else value)
        node = Node(tag.lower(), clean, [], self.stack[-1])
        self.stack[-1].children.append(node)
        return node
    def handle_starttag(self, tag, attrs):
        node = self._add(tag, attrs)
        if node.tag not in VOID_TAGS: self.stack.append(node)
    def handle_startendtag(self, tag, attrs):
        self._add(tag, attrs)
    def handle_endtag(self, tag):
        # Close the nearest matching element; stray closers do not hurt.
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag.lower():
                del self.stack[index:]
                return
    def handle_data(self, data):
        if data: self.stack[-1].children.append(data)
    def handle_comment(self, data):
        self.comments.append(data.strip())

def _walk(node):
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from _walk(child)

def _text_of(node):
    return " ".join(c if isinstance(c, str) else _text_of(c) for c in node.children)

class Page:
    """A parsed snapshot with the facts the checks need."""
    def __init__(self, html):
        parser = _Parser()
        parser.feed(html or "")
        parser.close()
        self.root, self.comments = parser.stack[0], parser.comments
        self.elements = list(_walk(self.root))
        self.url, self.visible_text = self._extract_url(), self._visible_text()
        self.signature, self.opaque = self._signature(), self._is_opaque()
    def is_visible(self, node):
        current = node
        while current is not None and current.tag != "[root]":
            attrs = current.attrs
            style = _norm(attrs.get("style", "")).replace(" ", "")
            if (current.tag in HIDDEN_TAGS or "hidden" in attrs
                    or _norm(attrs.get("aria-hidden")) == "true"
                    or "display:none" in style or "visibility:hidden" in style
                    or (current.tag == "input" and _norm(attrs.get("type")) == "hidden")):
                return False
            current = current.parent
        return True
    def _extract_url(self):
        """The recorded snapshot URL, or None; page links do not count."""
        for node in self.elements:
            if node.tag in ("html", "body"):
                found = next((node.attrs[key] for key in ("data-url", "data-current-url")
                              if node.attrs.get(key)), None)
                if found:
                    return found.strip()
        for comment in self.comments:
            match = re.match(r"(?:current[-_ ]?)?url\s*:\s*(\S+)", comment, re.I)
            if match:
                return match.group(1).strip()
        canonical = next((n.attrs["href"] for n in self.elements if n.tag == "link"
                          and "canonical" in _norm(n.attrs.get("rel"))
                          and n.attrs.get("href")), None)
        og_url = next((n.attrs["content"] for n in self.elements if n.tag == "meta"
                       and _norm(n.attrs.get("property")) == "og:url"
                       and n.attrs.get("content")), None)
        found = canonical or og_url
        return found.strip() if found else None
    def _visible_text(self):
        """Visible text plus alt, aria-label, placeholder, title. Field values
        do not count; sensitive ones must not leak into comparisons."""
        parts = []
        def visit(node):
            for child in node.children:
                if isinstance(child, str):
                    if node.tag not in HIDDEN_TAGS and self.is_visible(node):
                        parts.append(child)
                elif self.is_visible(child):
                    parts.extend(child.attrs[k] for k in
                                 ("alt", "aria-label", "placeholder", "title")
                                 if child.attrs.get(k))
                    if child.tag not in ("textarea", "select"):
                        visit(child)
        visit(self.root)
        return _norm(" ".join(parts))
    def label_text_for(self, node):
        node_id = node.attrs.get("id")
        if node_id:
            label = next((n for n in self.elements if n.tag == "label"
                          and n.attrs.get("for") == node_id), None)
            if label is not None: return _display_text(_text_of(label))
        current = node.parent
        while current is not None:
            if current.tag == "label": return _display_text(_text_of(current))
            current = current.parent
        return ""
    def field_value(self, node):
        if node.tag == "textarea":
            return _text_of(node).strip()
        if node.tag == "select":
            options = [n for n in _walk(node) if n.tag == "option"]
            chosen = next((o for o in options if "selected" in o.attrs),
                          options[0] if options else None)
            return "" if chosen is None else chosen.attrs.get(
                "value", _display_text(_text_of(chosen)))
        if node.tag == "input":
            if _norm(node.attrs.get("type") or "text") in ("checkbox", "radio"):
                return "true" if "checked" in node.attrs else "false"
            return node.attrs.get("value", "")
        return _display_text(_text_of(node))
    def is_sensitive(self, node, target_hint=""):
        """Whether a field's value must never be printed."""
        # Type, autocomplete, name, id, label, placeholder, target all count.
        if node is not None:
            haystack = " ".join(str(node.attrs.get(key, "")) for key in
                                ("name", "id", "aria-label", "placeholder", "title"))
            if (_norm(node.attrs.get("type")) == "password"
                    or set(_norm(node.attrs.get("autocomplete")).split())
                    & SENSITIVE_AUTOCOMPLETE
                    or SENSITIVE_RE.search(haystack + " " + self.label_text_for(node))):
                return True
        return bool(SENSITIVE_RE.search(str(target_hint or "")))
    def _signature(self):
        """Fingerprint of what is visible; sensitive fields add only SET/EMPTY."""
        items = []
        for node in self.elements:
            if not self.is_visible(node) or node.tag in ("html", "body"):
                continue
            token = ""
            if node.tag in FIELD_TAGS:
                value = self.field_value(node)
                token = ((("SET", len(value)) if value else ("EMPTY", 0))
                         if self.is_sensitive(node) else value)
            items.append((node.tag,) + tuple(node.attrs.get(k, "") for k in
                         ("id", "class", "aria-label", "placeholder", "alt", "name"))
                         + (token,))
        return (self.visible_text, tuple(items))
    def _is_opaque(self):
        if self.visible_text:
            return False
        return not any(self.is_visible(node)
                       and (node.tag in FIELD_TAGS or node.tag in ("a", "button"))
                       and (any(node.attrs.get(k) for k in
                                ("aria-label", "placeholder", "name", "id", "value"))
                            or _norm(_text_of(node)))
                       for node in self.elements)

class UnsupportedTarget(Exception):
    pass  # target is not one we can honestly evaluate

def _match_strings(page, node):
    values = [node.attrs.get(key, "") for key in
              ("id", "name", "aria-label", "placeholder", "title", "alt")]
    if node.tag == "input" and _norm(node.attrs.get("type")) in ("button", "submit", "reset"):
        values.append(node.attrs.get("value", ""))
    if node.tag in FIELD_TAGS or node.tag == "label":
        values.append(page.label_text_for(node))
    values.append(_text_of(node))
    return [_norm(v) for v in values if _norm(v)]

def _plain_matches(page, text, only=None):
    """Match plain text exactly first, then by substring, smallest element first."""
    wanted = _norm(text)
    if not wanted:
        raise UnsupportedTarget("empty target")
    candidates = []
    for node in page.elements:
        if node.tag in ("html", "body", "head") or not page.is_visible(node):
            continue
        if only == "label" and node.tag != "label":
            continue
        strings = ([_norm(node.attrs.get("placeholder", ""))] if only == "placeholder"
                   else [_norm(_text_of(node))] if only == "text"
                   else _match_strings(page, node))
        rank = 0 if wanted in strings else 1 if any(wanted in s for s in strings) else None
        if rank is not None:
            candidates.append((rank, len(_norm(_text_of(node))), node))
    best = min((item[0] for item in candidates), default=0)
    chosen = sorted((c for c in candidates if c[0] == best), key=lambda item: item[1])
    return [item[2] for item in chosen]

_SELECTOR_RE = re.compile(r"^(?P<tag>[a-zA-Z][\w-]*)?(?P<parts>(?:[#.][\w-]+|\[[^\]]+\])*)$")
_ATTR_RE = re.compile(r"\[\s*([\w-]+)\s*(?:=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\]\s]+))\s*)?\]")

def _selector_matches(page, target):
    match = _SELECTOR_RE.match(target)
    if not match or not (match.group("tag") or match.group("parts")):
        raise UnsupportedTarget(target)
    tag, parts = _norm(match.group("tag") or ""), match.group("parts") or ""
    ids = re.findall(r"#([\w-]+)", parts)
    classes = set(re.findall(r"\.([\w-]+)", parts))
    attrs = [(m.group(1).lower(), next((g for g in m.groups()[1:] if g is not None), None))
             for m in _ATTR_RE.finditer(parts)]
    return [node for node in page.elements
            if page.is_visible(node) and (not tag or node.tag == tag)
            and (not ids or node.attrs.get("id") in ids)
            and classes.issubset(node.attrs.get("class", "").split())
            and all(name in node.attrs and (value is None or node.attrs[name] == value)
                    for name, value in attrs)]

def find_elements(page, target):
    """Find visible elements for a selector-ish target."""
    if target is None or not str(target).strip():
        raise UnsupportedTarget("missing target")
    text = str(target).strip()
    lowered = text.casefold()
    prefix = next((p for p in ("text=", "label=", "placeholder=")
                   if lowered.startswith(p)), None)
    if prefix: return _plain_matches(page, text[len(prefix):], only=prefix[:-1])
    if text.startswith("//") or any(token in lowered for token in
                                    (">>", " > ", " + ", " ~ ", ":nth", ":first",
                                     ":last", ",")):
        raise UnsupportedTarget(text)
    if (text[0] in "#.[" or "[" in text or _norm(text) in KNOWN_TAGS
            or re.fullmatch(r"[a-zA-Z][\w-]*([#.][\w-]+)+", text)):
        return _selector_matches(page, text)
    return _plain_matches(page, text)

def find_field(page, target):
    """Find the field a target means, following labels if needed."""
    matches = find_elements(page, target)
    fields = [n for n in matches if n.tag in FIELD_TAGS or "contenteditable" in n.attrs]
    if fields: return fields[0]
    for node in matches:
        if node.tag == "label" and node.attrs.get("for"):
            labelled = next((n for n in page.elements if n.tag in FIELD_TAGS
                             and n.attrs.get("id") == node.attrs["for"]), None)
            if labelled is not None:
                return labelled
        inner = [n for n in _walk(node) if n.tag in FIELD_TAGS]
        if len(inner) == 1: return inner[0]
    # A hidden field cannot be filled by hand, but its value can be checked.
    if isinstance(target, str) and target.strip().startswith("#"):
        return next((n for n in page.elements if n.tag in FIELD_TAGS
                     and n.attrs.get("id") == target.strip()[1:]), None)
    return None

class CheckResult(NamedTuple):
    """One check's outcome; detail never carries sensitive values."""
    check: str
    status: str
    detail: str
    def to_dict(self):
        return {"check": self.check, "status": self.status, "detail": self.detail}

_result = CheckResult  # short alias; check functions return many of these

class Result(NamedTuple):
    """The overall verdict plus every check that produced it."""
    status: str
    checks: list
    def _first(self, status):
        return next((c.check for c in self.checks if c.status == status), None)
    failing_check = property(lambda self: self._first(NOT_VERIFIED))
    unknown_check = property(lambda self: self._first(UNKNOWN))
    def to_dict(self):
        return {"status": self.status, "failing_check": self.failing_check,
                "unknown_check": self.unknown_check,
                "checks": [item.to_dict() for item in self.checks]}
    def __str__(self):
        head = ([f"failing check: {self.failing_check}"] if self.failing_check
                else [f"unknown check: {self.unknown_check}"] if self.unknown_check
                else [])
        lines = [self.status] + head + [f"- {i.check}: {i.detail}" for i in self.checks]
        return "\n".join(lines)

def _looks_like_url(text):
    text = text.strip() if isinstance(text, str) else ""
    return ("://" in text or text.startswith("/")
            or bool(re.search(r"\.(html?|php|aspx?)(\?|#|$)", text)))

def _safe_url(url):
    """Strip query and fragment; URLs can carry one-time tokens."""
    return "(none recorded)" if not url else re.split(r"[?#]", str(url), maxsplit=1)[0]

def _clean_url(value):
    return ("" if value is None else str(value).strip()) or None

def _first_url(action, *keys):
    return next((_clean_url(action.get(k)) for k in keys if _clean_url(action.get(k))), None)

def _parse_expect_entry(entry, action):
    """Normalise one expect entry; unknown names become UNKNOWN later."""
    if isinstance(entry, dict):
        get = entry.get
        raw = get("check") or get("type") or get("kind") or get("name") or ""
        name = _norm(raw).replace(" ", "_").replace("-", "_")
        return {"check": CHECK_ALIASES.get(name, name), "text": get("text"),
                "target": get("target", get("selector")),
                "value": get("value", get("expected", get("to", get("url"))))}
    match = re.match(r"^([a-zA-Z_][\w-]*)\s*(?::|=)?\s*(.*)$", str(entry).strip(), re.S)
    if not match:
        return {"check": "", "text": None, "target": None, "value": None}
    raw_name = _norm(match.group(1)).replace("-", "_")
    name = CHECK_ALIASES.get(raw_name, raw_name)
    rest = match.group(2).strip()
    if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in "\"'":
        rest = rest[1:-1]
    parsed = {"check": name, "text": None, "target": None, "value": None}
    key = {"text_appears": "text", "text_gone": "text",
           "element_appears": "target", "url_changed": "value"}.get(name)
    if name == "field_value":
        if "=" in rest and " " not in rest.split("=", 1)[0]:
            parsed["target"], parsed["value"] = rest.split("=", 1)
        else:
            parsed["target"] = rest or action.get("target")
            parsed["value"] = action.get("value")
    elif key:
        parsed[key] = rest or (action.get(key) if key in ("text", "target") else None)
    return parsed

def _default_checks(action):
    kind = _norm(action.get("kind") or action.get("type") or "")
    if kind == "fill":
        return [{"check": "field_value", "text": None, "target": action.get("target"),
                 "value": action.get("value")}]
    if kind == "navigate":
        destination = _first_url(action, "url", "to_url", "value", "target")
        return [{"check": "url_changed", "text": None, "target": None,
                 "value": destination if _looks_like_url(destination) else None}]
    if kind == "click":
        return [{"check": "visible_change", "text": None,
                 "target": action.get("target"), "value": None}]
    return [{"check": "", "text": None, "target": None, "value": None}]

def _check_url_changed(before, after, action, spec):
    """Action before_url/after_url must pair up; aliases and snapshot URLs are
    only used when neither canonical field is given."""
    action_before, action_after = (_clean_url(action.get(k))
                                   for k in ("before_url", "after_url"))
    if bool(action_before) != bool(action_after):
        return _result("url_changed", UNKNOWN,
                       "can't tell; only one of before_url and after_url was given")
    before_url = action_before or _first_url(action, "url_before", "from_url") or before.url
    after_url = action_after or _first_url(action, "url_after", "to_url") or after.url
    destination = spec.get("value")
    if destination and not _looks_like_url(str(destination)):
        destination = None
    if after_url and destination and not (
            after_url == str(destination).strip()
            or _safe_url(after_url).endswith(str(destination).split("?")[0])):
        return _result("url_changed", NOT_VERIFIED,
                       f"after URL {_safe_url(after_url)} doesn't match the "
                       f"destination {_safe_url(destination)}")
    if before_url and after_url and before_url == after_url:
        return _result("url_changed", NOT_VERIFIED,
                       f"URL didn't change; it's still {_safe_url(after_url)}")
    if after_url and destination:
        return _result("url_changed", VERIFIED,
                       f"after URL is {_safe_url(after_url)}, as expected")
    if not before_url or not after_url:
        side = "before" if not before_url else "after"
        return _result("url_changed", UNKNOWN, "can't tell from static HTML; a URL "
                       f"isn't recorded for the {side} snapshot")
    return _result("url_changed", VERIFIED,
                   f"URL changed from {_safe_url(before_url)} to {_safe_url(after_url)}")

def _appears_result(label, in_before, in_after, before, after, noun):
    """Shared appeared logic for text and elements, opaque-aware."""
    readable = "text" if noun == "text" else "content"
    if in_after and not in_before and not before.opaque:
        return _result(label, VERIFIED, f"{noun} wasn't visible before and is now")
    if in_after and in_before:
        return _result(label, NOT_VERIFIED, f"{noun} was already visible before the step")
    if in_after and before.opaque:
        return _result(label, UNKNOWN, "can't tell whether it appeared; the "
                       f"before page doesn't expose readable {readable}")
    if after.opaque:
        return _result(label, UNKNOWN, "can't tell; the after page doesn't "
                       f"expose readable {readable}")
    return _result(label, NOT_VERIFIED, f"{noun} isn't visible in the after snapshot")

def _check_text(before, after, spec, appears):
    name = "text_appears" if appears else "text_gone"
    text = spec.get("text")
    label = f"{name} {_display_text(text)!r}" if text else name
    if not text or not _norm(text):
        return _result(label, UNKNOWN, "can't tell; no text was given to look for")
    wanted = _norm(text)
    in_before, in_after = wanted in before.visible_text, wanted in after.visible_text
    if appears: return _appears_result(label, in_before, in_after, before, after, "text")
    if in_before and not in_after and not after.opaque:
        return _result(label, VERIFIED, "text was visible before and isn't now")
    if in_after:
        return _result(label, NOT_VERIFIED, "text is still visible in the after snapshot")
    if before.opaque or after.opaque:
        return _result(label, UNKNOWN,
                       "can't tell; a snapshot doesn't expose readable text")
    return _result(label, NOT_VERIFIED, "text wasn't visible before either, "
                   "so its absence proves nothing")

def _check_element_appears(before, after, action, spec):
    target = spec.get("target")
    label = f"element_appears {target}" if target else "element_appears"
    try:
        in_before = bool(find_elements(before, target))
        in_after = bool(find_elements(after, target))
    except UnsupportedTarget:
        return _result(label, UNKNOWN, "can't evaluate that target from static "
                       "HTML; it isn't a supported selector-ish form")
    return _appears_result(label, in_before, in_after, before, after, "element")

def _values_match(actual, expected):
    if isinstance(expected, bool):
        expected = "true" if expected else "false"
    expected_text = "" if expected is None else str(expected)
    if _norm(actual) in ("true", "false"):
        synonyms = {**dict.fromkeys(("true", "checked", "on", "yes"), "true"),
                    **dict.fromkeys(("false", "unchecked", "off", "no", ""), "false")}
        if _norm(expected_text) in synonyms:
            return _norm(actual) == synonyms[_norm(expected_text)]
    return actual.strip() == expected_text.strip()

def _shown_value(page, node, target, value):
    if page.is_sensitive(node, target):
        return "SET" if value not in (None, "") else "EMPTY"
    text = "" if value is None else str(value)
    return repr(text[:77] + "..." if len(text) > 80 else text)

def _check_field_value(before, after, action, spec):
    """State check: already holding the value passes; no expected value is UNKNOWN."""
    target = spec.get("target") or action.get("target")
    expected = spec.get("value") if spec.get("value") is not None else action.get("value")
    label = f"field_value {target}" if target else "field_value"
    if not target or expected is None:
        missing = "field target" if not target else "expected value for the field"
        return _result(label, UNKNOWN, f"can't tell; no {missing} was given")
    try:
        node = find_field(after, target)
    except UnsupportedTarget:
        return _result(label, UNKNOWN, "can't evaluate that target from static "
                       "HTML; it isn't a supported selector-ish form")
    if node is None:
        return _result(label, UNKNOWN if after.opaque else NOT_VERIFIED,
                       "can't tell; the after page doesn't expose its fields"
                       if after.opaque else "field isn't present in the after snapshot")
    actual = after.field_value(node)
    shown_actual = _shown_value(after, node, target, actual)
    if _values_match(actual, expected):
        return _result(label, VERIFIED, f"field value is {shown_actual}, as expected")
    return _result(label, NOT_VERIFIED, f"field value is {shown_actual}, not "
                   f"{_shown_value(after, node, target, expected)}")

def _check_visible_change(before, after, action, spec):
    """A URL change counts too; both pages opaque and identical is UNKNOWN."""
    before_url = _clean_url(action.get("before_url")) or before.url
    after_url = _clean_url(action.get("after_url")) or after.url
    if before_url and after_url and before_url != after_url:
        return _result("visible_change", VERIFIED, "the URL changed, so the page moved on")
    if before.signature != after.signature:
        return _result("visible_change", VERIFIED, "visible text or elements changed")
    if before.opaque and after.opaque:
        return _result("visible_change", UNKNOWN, "can't tell; neither snapshot "
                       "exposes readable content, so a drawn change wouldn't "
                       "show in the HTML")
    return _result("visible_change", NOT_VERIFIED,
                   "nothing visible changed between the snapshots")

def verify_step(before_html, after_html, action):
    """Verify one step; a definite failure beats an unknown check."""
    if isinstance(action, str):
        try:
            action = json.loads(action)
        except ValueError:
            action = {}
    if not isinstance(action, dict):
        action = {}
    before, after = Page(before_html), Page(after_html)
    raw_expect = action.get("expect", action.get("expects", action.get("checks")))
    entries = raw_expect if isinstance(raw_expect, list) else [raw_expect] if raw_expect else []
    specs = ([_parse_expect_entry(entry, action) for entry in entries]
             if entries else _default_checks(action))
    handlers = {"url_changed": _check_url_changed,
                "element_appears": _check_element_appears,
                "field_value": _check_field_value,
                "visible_change": _check_visible_change}
    results = []
    for spec in specs:
        name = spec.get("check") or ""
        if name in handlers:
            results.append(handlers[name](before, after, action, spec))
        elif name in ("text_appears", "text_gone"):
            results.append(_check_text(before, after, spec,
                                       appears=name == "text_appears"))
        elif not name:
            results.append(_result("default", UNKNOWN, "can't tell what success "
                                   "looks like; the action kind isn't click, fill, "
                                   "or navigate and no expect list was given"))
        else:
            results.append(_result(name, UNKNOWN, "can't run that check; it isn't "
                                   "one we know how to evaluate from static HTML"))
    status = (NOT_VERIFIED if any(i.status == NOT_VERIFIED for i in results)
              else UNKNOWN if any(i.status == UNKNOWN for i in results) or not results
              else VERIFIED)
    return Result(status, results)

def _load_action(text):
    return (json.loads(Path(text).read_text(encoding="utf-8"))
            if text and Path(text).is_file() else json.loads(text))

def main(argv=None):
    """Exit 0 VERIFIED, 1 NOT_VERIFIED, 2 UNKNOWN (unreadable inputs too)."""
    parser = argparse.ArgumentParser(
        description="Verify a browser step from before and after HTML.")
    parser.add_argument("before", help="path to the before HTML snapshot")
    parser.add_argument("after", help="path to the after HTML snapshot")
    parser.add_argument("action", nargs="?", help="path to an action JSON file, or JSON text")
    parser.add_argument("--action-json", help="action JSON text, if it isn't a file")
    args = parser.parse_args(argv)
    try:
        before_html, after_html = (Path(p).read_text(encoding="utf-8", errors="replace")
                                   for p in (args.before, args.after))
        action_text = args.action_json or args.action
        if not action_text: raise ValueError("no action JSON was given")
        action = _load_action(action_text)
    except (OSError, ValueError) as error:
        print(f"{UNKNOWN}\n- input: can't verify; {error}")
        return 2
    result = verify_step(before_html, after_html, action)
    print(result)
    return {VERIFIED: 0, NOT_VERIFIED: 1, UNKNOWN: 2}[result.status]

if __name__ == "__main__":
    sys.exit(main())
