"""Deterministic browser flow runner with a narrow model fallback.

The core logic (flow validation, step execution, stop detection, fallback,
logging) talks to a small page interface, so it can be unit tested with a
fake page. The Playwright adapter at the bottom is the only part that needs
Playwright, and it is imported lazily so this module loads without it.

Safety rules, enforced in code:
- No sign-in automation. If a sign-in, payment, or CAPTCHA marker is
  present before or after a step, the run stops and reports needs_person.
- A fill step whose selector mentions a password is rejected at validation.
- The fallback only picks one listed candidate element or answers NONE.
  It never types free-form actions and never sees credentials.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field

ACTIONS = ("click", "fill", "wait_for", "expect")
EXPECT_KEYS = ("selector_visible", "text_present", "url_contains")
STEP_KEYS = {
    "id", "goal", "action", "selector", "text", "value", "expect",
    "timeout_ms", "if_hidden_click", "dismiss_selector", "opens_new_tab",
}
FLOW_KEYS = {"name", "start_url", "dismiss_selectors", "steps"}
DEFAULT_TIMEOUT_MS = 5000


class FlowError(ValueError):
    """Raised when a flow file is malformed."""


# --------------------------------------------------------------------------
# Flow validation
# --------------------------------------------------------------------------

def _require_str(step, key, where):
    value = step.get(key)
    if not isinstance(value, str) or not value.strip():
        raise FlowError(f"{where}: '{key}' must be a non-empty string")
    return value


def validate_flow(flow):
    """Validate a parsed flow dict. Returns the flow, raises FlowError."""
    if not isinstance(flow, dict):
        raise FlowError("flow must be a JSON object")
    unknown = set(flow) - FLOW_KEYS
    if unknown:
        raise FlowError(f"flow: unknown keys {sorted(unknown)}")
    if "name" in flow and not isinstance(flow["name"], str):
        raise FlowError("flow: 'name' must be a string")
    if "start_url" in flow and not isinstance(flow["start_url"], str):
        raise FlowError("flow: 'start_url' must be a string")
    dismiss = flow.get("dismiss_selectors", [])
    if not isinstance(dismiss, list) or not all(
        isinstance(s, str) and s.strip() for s in dismiss
    ):
        raise FlowError("flow: 'dismiss_selectors' must be a list of selectors")
    steps = flow.get("steps")
    if not isinstance(steps, list) or not steps:
        raise FlowError("flow: 'steps' must be a non-empty list")

    seen_ids = set()
    for i, step in enumerate(steps):
        where = f"step {i}"
        if not isinstance(step, dict):
            raise FlowError(f"{where}: must be an object")
        unknown = set(step) - STEP_KEYS
        if unknown:
            raise FlowError(f"{where}: unknown keys {sorted(unknown)}")
        step_id = _require_str(step, "id", where)
        where = f"step '{step_id}'"
        if step_id in seen_ids:
            raise FlowError(f"{where}: duplicate id")
        seen_ids.add(step_id)
        _require_str(step, "goal", where)
        action = step.get("action")
        if action not in ACTIONS:
            raise FlowError(f"{where}: 'action' must be one of {ACTIONS}")

        timeout = step.get("timeout_ms", DEFAULT_TIMEOUT_MS)
        if not isinstance(timeout, int) or isinstance(timeout, bool) \
                or not 1 <= timeout <= 60000:
            raise FlowError(f"{where}: 'timeout_ms' must be an int from 1 to 60000")
        for flag in ("opens_new_tab",):
            if flag in step and not isinstance(step[flag], bool):
                raise FlowError(f"{where}: '{flag}' must be true or false")
        if step.get("opens_new_tab") and action != "click":
            raise FlowError(f"{where}: 'opens_new_tab' only applies to click")
        if "if_hidden_click" in step:
            if action not in ("click", "fill"):
                raise FlowError(f"{where}: 'if_hidden_click' only applies to click or fill")
            _require_str(step, "if_hidden_click", where)
        if "dismiss_selector" in step:
            _require_str(step, "dismiss_selector", where)

        if action in ("click", "fill"):
            selector = _require_str(step, "selector", where)
            if "password" in selector.lower():
                raise FlowError(
                    f"{where}: refusing a selector that mentions a password; "
                    "sign-in is a person's job, not a flow's"
                )
        if action == "fill" and not isinstance(step.get("value"), str):
            raise FlowError(f"{where}: fill needs a string 'value'")
        if action == "wait_for":
            has_selector = isinstance(step.get("selector"), str) and step["selector"].strip()
            has_text = isinstance(step.get("text"), str) and step["text"].strip()
            if bool(has_selector) == bool(has_text):
                raise FlowError(f"{where}: wait_for needs exactly one of 'selector' or 'text'")
        if action == "expect" and ("selector" in step or "value" in step):
            raise FlowError(f"{where}: expect steps carry only an 'expect' check")

        expect = step.get("expect")
        if not isinstance(expect, dict) or not expect:
            raise FlowError(f"{where}: every step needs a non-empty 'expect' check")
        bad = set(expect) - set(EXPECT_KEYS)
        if bad:
            raise FlowError(f"{where}: unknown expect keys {sorted(bad)}")
        for key, value in expect.items():
            if not isinstance(value, str) or not value.strip():
                raise FlowError(f"{where}: expect '{key}' must be a non-empty string")
    return flow


# --------------------------------------------------------------------------
# Stop detection (sign-in, payment, CAPTCHA)
# --------------------------------------------------------------------------

def detect_stop(snapshot):
    """Return a list of stop kinds present in a page snapshot.

    The snapshot comes from the page adapter and carries: url, title, text
    (visible text), has_visible_password, has_username_field,
    has_card_field, has_captcha_widget, frame_urls.

    Honest limits of these heuristics:
    - A visible password field always stops the run, even on a
      change-password or account-settings page. That is the safe side.
    - A bare "Sign in" link in a page header does not stop the run, because
      most sites carry one. Sign-in text only counts with a username field
      on a login-looking URL, or when a password field is visible.
    - Payment and CAPTCHA widgets often live in cross-origin frames, where
      their fields can't be read. The adapter therefore also reports frame
      URLs, and known widget hosts count as markers. A widget served from
      an unknown host with no readable text would be missed.
    - Text markers are English only. A localized sign-in or payment page
      with no password or card field visible could slip through, which is
      why the password and card field checks carry the real weight.
    - Hidden fields don't count. A sign-in form sitting hidden in the page
      (a common pattern) won't stop a flow that never opens it, and that's
      intended. The moment it becomes visible, the next check stops.
    """
    kinds = []
    text = (snapshot.get("text") or "").lower()
    url = (snapshot.get("url") or "").lower()
    frames = " ".join(snapshot.get("frame_urls") or []).lower()

    captcha_text = any(p in text for p in (
        "captcha", "i'm not a robot", "i am not a robot",
        "verify you are human", "verify that you are human",
        "prove you are human",
    ))
    captcha_frame = any(h in frames for h in (
        "recaptcha", "hcaptcha", "turnstile", "challenges.cloudflare.com",
    ))
    if snapshot.get("has_captcha_widget") or captcha_text or captcha_frame:
        kinds.append("captcha")

    payment_text = "card number" in text and any(p in text for p in (
        "cvv", "cvc", "expiry", "expiration", "security code",
    ))
    payment_frame = any(h in frames for h in ("js.stripe.com", "checkout."))
    if snapshot.get("has_card_field") or payment_text or payment_frame:
        kinds.append("payment")

    login_url = any(p in url for p in ("/login", "/signin", "/sign-in", "/auth"))
    if snapshot.get("has_visible_password") or (
        login_url and snapshot.get("has_username_field")
    ):
        kinds.append("sign_in")
    return kinds


# --------------------------------------------------------------------------
# Fallback hook
# --------------------------------------------------------------------------

class StubFallback:
    """Fallback stub that reads answers from a dict or a JSON file.

    Answers are keyed by step id. Each answer is an integer index into the
    candidate list, the string "NONE", or an object like {"index": 2}.
    A step with no answer counts as NONE. This stands in for a local model
    that receives the step goal plus candidate elements (text, role,
    position) and must answer with one index or NONE.
    """

    def __init__(self, answers):
        if not isinstance(answers, dict):
            raise FlowError("fallback answers must be a JSON object keyed by step id")
        self.answers = answers

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh))

    def __call__(self, goal, candidates, step):
        answer = self.answers.get(step["id"], "NONE")
        if isinstance(answer, dict):
            answer = answer.get("index", "NONE")
        if isinstance(answer, str) and answer.strip().upper() == "NONE":
            return None
        return answer


# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------

class JsonlLogger:
    """Appends one JSON object per line. Also keeps records in memory."""

    def __init__(self, path=None):
        self.path = path
        self.records = []
        self._fh = open(path, "a", encoding="utf-8") if path else None

    def __call__(self, record):
        self.records.append(record)
        if self._fh:
            self._fh.write(json.dumps(record) + "\n")
            self._fh.flush()

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None


@dataclass
class RunResult:
    status: str  # "ok", "failed", or "needs_person"
    reason: str = ""
    failed_step_id: str | None = None
    script_steps: int = 0
    model_steps: int = 0
    fallback_calls: int = 0
    seconds: float = 0.0
    records: list = field(default_factory=list)


# --------------------------------------------------------------------------
# Core runner. Page interface (fake pages in tests implement the same):
#   url() -> str
#   snapshot() -> dict (see detect_stop)
#   exists(selector), is_visible(selector), is_covered(selector) -> bool
#   click(selector, timeout_ms, expect_new_tab=False)
#   fill(selector, value, timeout_ms)
#   wait_for(selector=None, text=None, timeout_ms=...) -> bool
#   text_present(text) -> bool
#   candidates() -> [{text, role, position:{x,y}, selector, tag}]
#   click_candidate(candidate, timeout_ms, expect_new_tab=False)
#   fill_candidate(candidate, value, timeout_ms)
#   page_count() -> int, adopt_newest_page()
# --------------------------------------------------------------------------

def _check_expect(page, expect):
    """Return (ok, detail) for an expect dict. All keys must pass."""
    failures = []
    for key, value in expect.items():
        if key == "selector_visible" and not page.is_visible(value):
            failures.append(f"selector not visible: {value}")
        elif key == "text_present" and not page.text_present(value):
            failures.append(f"text not present: {value!r}")
        elif key == "url_contains" and value not in page.url():
            failures.append(f"url {page.url()!r} does not contain {value!r}")
    return (not failures), "; ".join(failures)


def _public_candidates(candidates):
    return [
        {
            "index": i,
            "text": c.get("text", ""),
            "role": c.get("role", ""),
            "position": c.get("position", {}),
        }
        for i, c in enumerate(candidates)
    ]


def run_flow(flow, page, fallback=None, log=None):
    """Run a validated flow against a page. Stops at the first failure."""
    validate_flow(flow)
    logger = log if log is not None else JsonlLogger()
    records = logger.records if isinstance(logger, JsonlLogger) else []
    result = RunResult(status="ok", records=records)
    run_start = time.monotonic()
    logger({
        "event": "run_start", "flow": flow.get("name", ""),
        "url": page.url(), "steps": len(flow["steps"]),
    })

    def finish(status, reason="", step_id=None):
        result.status = status
        result.reason = reason
        result.failed_step_id = step_id
        result.seconds = round(time.monotonic() - run_start, 3)
        logger({
            "event": "run_end", "status": status, "reason": reason,
            "failed_step_id": step_id,
            "script_steps": result.script_steps,
            "model_steps": result.model_steps,
            "fallback_calls": result.fallback_calls,
            "seconds": result.seconds,
        })
        return result

    def stop_check(step_id, when):
        kinds = detect_stop(page.snapshot())
        if not kinds:
            return None
        logger({
            "event": "stop", "kind": "needs_person", "markers": kinds,
            "step_id": step_id, "when": when, "url": page.url(),
        })
        return finish(
            "needs_person",
            f"{'/'.join(kinds)} marker present {when} step '{step_id}'; "
            "a person needs to take over",
            step_id,
        )

    def ask_fallback(step, why):
        """Ask the fallback to pick a candidate. Returns candidate or None."""
        candidates = page.candidates()
        if step["action"] == "fill":
            candidates = [
                c for c in candidates
                if c.get("tag") in ("input", "textarea")
                or c.get("role") in ("textbox", "searchbox", "combobox")
            ]
        public = _public_candidates(candidates)
        snapshot = page.snapshot()
        start = time.monotonic()
        answer = None
        invalid = None
        if fallback is not None:
            raw = fallback(step["goal"], public, step)
            if raw is None or (isinstance(raw, str) and raw.strip().upper() == "NONE"):
                answer = None
            elif isinstance(raw, int) and not isinstance(raw, bool) \
                    and 0 <= raw < len(candidates):
                answer = raw
            else:
                invalid = repr(raw)
        seconds = round(time.monotonic() - start, 3)
        result.fallback_calls += 1
        chosen = candidates[answer] if answer is not None else None
        logger({
            "event": "fallback_call",
            "step_id": step["id"],
            "goal": step["goal"],
            "why": why,
            "configured": fallback is not None,
            "candidates": public,
            "answer": answer if answer is not None else "NONE",
            "invalid_answer": invalid,
            # The chosen selector is logged for the owner, never sent to the
            # model. It is what turns this call into a script step later.
            "chosen_selector": chosen.get("selector") if chosen else None,
            "page_state": {
                "url": snapshot.get("url", ""),
                "title": snapshot.get("title", ""),
                "text_excerpt": (snapshot.get("text") or "")[:500],
            },
            "seconds": seconds,
        })
        return chosen

    def ensure_target(step):
        """Make the step's selector usable, or fall back to a candidate.

        Returns (actor, candidate_or_None, error_or_None). Covers the
        predictable shapes: a menu item that is present but hidden (click
        the declared reveal control first), and a popup covering the target
        (click a declared dismiss control first).
        """
        selector = step["selector"]
        timeout = step.get("timeout_ms", DEFAULT_TIMEOUT_MS)
        if page.exists(selector) and not page.is_visible(selector) \
                and step.get("if_hidden_click"):
            page.click(step["if_hidden_click"], timeout)
        if not page.is_visible(selector):
            why = "selector present but hidden" if page.exists(selector) \
                else "selector not found"
            candidate = ask_fallback(step, why)
            if candidate is None:
                return "model", None, f"{why}: {selector}, fallback answered NONE"
            return "model", candidate, None
        if page.is_covered(selector):
            dismissals = []
            if step.get("dismiss_selector"):
                dismissals.append(step["dismiss_selector"])
            dismissals.extend(flow.get("dismiss_selectors", []))
            for dismiss in dismissals:
                if page.is_visible(dismiss):
                    page.click(dismiss, timeout)
                if not page.is_covered(selector):
                    break
            if page.is_covered(selector):
                return "script", None, (
                    f"target is covered by another element and no declared "
                    f"dismiss control cleared it: {selector}"
                )
        return "script", None, None

    for step in flow["steps"]:
        step_id = step["id"]
        stopped = stop_check(step_id, "before")
        if stopped is not None:
            return stopped
        timeout = step.get("timeout_ms", DEFAULT_TIMEOUT_MS)
        pages_before = page.page_count()
        actor = "script"
        step_start = time.monotonic()
        error = None
        try:
            action = step["action"]
            if action in ("click", "fill"):
                actor, candidate, error = ensure_target(step)
                if error is None:
                    if action == "click":
                        # Arm the new-tab listener before clicking. A tab
                        # that opens with nobody listening can be missed,
                        # which is why declared tabs are the reliable path
                        # and undeclared-tab detection is best effort.
                        new_tab = bool(step.get("opens_new_tab"))
                        if candidate is not None:
                            page.click_candidate(candidate, timeout,
                                                 expect_new_tab=new_tab)
                        else:
                            page.click(step["selector"], timeout,
                                       expect_new_tab=new_tab)
                    else:
                        if candidate is not None:
                            page.fill_candidate(candidate, step["value"], timeout)
                        else:
                            page.fill(step["selector"], step["value"], timeout)
            elif action == "wait_for":
                if not page.wait_for(step.get("selector"), step.get("text"), timeout):
                    error = "wait_for timed out"
            # action == "expect" does nothing; the check below is the step.
        except Exception as exc:  # page errors fail the step, never retry blind
            error = f"{type(exc).__name__}: {str(exc)[:300]}"

        # New tab shape: a copy or open action that lands in a new tab.
        # Declared in the flow, the runner adopts the newest page. Not
        # declared, it stops, because later steps would act on the wrong tab.
        if error is None and page.page_count() > pages_before:
            if step.get("opens_new_tab"):
                page.adopt_newest_page()
                logger({"event": "new_tab_adopted", "step_id": step_id,
                        "url": page.url()})
            else:
                error = "a new tab opened but the step didn't declare opens_new_tab"
        elif error is None and step.get("opens_new_tab") \
                and page.page_count() == pages_before:
            error = "step declared opens_new_tab but no new tab opened"

        seconds = round(time.monotonic() - step_start, 3)
        if actor == "model":
            result.model_steps += 1
        else:
            result.script_steps += 1

        if error is not None:
            logger({"event": "step", "step_id": step_id, "action": step["action"],
                    "actor": actor, "ok": False, "detail": error,
                    "seconds": seconds, "url": page.url()})
            return finish("failed", error, step_id)

        stopped = stop_check(step_id, "after")
        if stopped is not None:
            logger({"event": "step", "step_id": step_id, "action": step["action"],
                    "actor": actor, "ok": True,
                    "detail": "step ran, then a stop marker appeared",
                    "seconds": seconds, "url": page.url()})
            return stopped

        ok, detail = _check_expect(page, step["expect"])
        logger({"event": "step", "step_id": step_id, "action": step["action"],
                "actor": actor, "ok": ok, "detail": detail,
                "seconds": seconds, "url": page.url()})
        if not ok:
            # No fallback after a failed check. The action already happened,
            # so the page may be in a state nobody planned for. Stop and
            # report instead of letting a model improvise from there.
            return finish("failed", f"expect check failed: {detail}", step_id)

    return finish("ok")


# --------------------------------------------------------------------------
# Playwright adapter (sync API). Imported lazily in main().
# --------------------------------------------------------------------------

_SNAPSHOT_JS = """
() => {
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.display !== 'none'
      && s.visibility !== 'hidden';
  };
  const inputs = [...document.querySelectorAll('input')].filter(visible);
  const attr = (el, name) => (el.getAttribute(name) || '').toLowerCase();
  return {
    url: location.href,
    title: document.title,
    text: document.body ? document.body.innerText.slice(0, 4000) : '',
    has_visible_password: inputs.some(el => el.type === 'password'),
    has_username_field: inputs.some(el =>
      el.type === 'email' || ['username', 'email'].includes(attr(el, 'autocomplete'))),
    has_card_field: inputs.some(el =>
      attr(el, 'autocomplete').startsWith('cc-')
      || /card[-_ ]?number|cc[-_ ]?number/.test(
           (el.id + ' ' + el.name + ' ' + attr(el, 'aria-label')).toLowerCase())),
    has_captcha_widget: [...document.querySelectorAll(
      '.g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*="recaptcha"],'
      + ' iframe[src*="hcaptcha"], iframe[src*="turnstile"]')].some(visible),
  };
}
"""

_CANDIDATES_JS = """
() => {
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.display !== 'none'
      && s.visibility !== 'hidden';
  };
  const selectorFor = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && node.tagName !== 'BODY') {
      let part = node.tagName.toLowerCase();
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter(c => c.tagName === node.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(' > ');
  };
  const els = [...document.querySelectorAll(
    'button, a, input, select, textarea, [role="button"], [role="menuitem"],'
    + ' [role="link"], [role="tab"]')].filter(visible);
  return els.slice(0, 40).map(el => {
    const r = el.getBoundingClientRect();
    const text = (el.innerText || el.value || el.placeholder
      || el.getAttribute('aria-label') || '').trim().slice(0, 80);
    return {
      text: text,
      role: el.getAttribute('role') || el.tagName.toLowerCase(),
      tag: el.tagName.toLowerCase(),
      position: {x: Math.round(r.left + r.width / 2),
                 y: Math.round(r.top + r.height / 2)},
      selector: selectorFor(el),
    };
  });
}
"""

_COVERED_JS = """
(selector) => {
  const el = document.querySelector(selector);
  if (!el) return false;
  const r = el.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (!hit || hit === el || el.contains(hit)) return false;
  return true;
}
"""


class PlaywrightPage:
    """Adapts a Playwright sync page to the core page interface."""

    def __init__(self, page):
        self.page = page

    def url(self):
        return self.page.url

    def snapshot(self):
        snap = self.page.evaluate(_SNAPSHOT_JS)
        snap["frame_urls"] = [f.url for f in self.page.frames]
        return snap

    def exists(self, selector):
        return self.page.locator(selector).count() > 0

    def is_visible(self, selector):
        loc = self.page.locator(selector)
        return loc.count() > 0 and loc.first.is_visible()

    def is_covered(self, selector):
        try:
            return bool(self.page.evaluate(_COVERED_JS, selector))
        except Exception:
            return False

    def click(self, selector, timeout_ms=DEFAULT_TIMEOUT_MS,
              expect_new_tab=False):
        if not expect_new_tab:
            self.page.locator(selector).first.click(timeout=timeout_ms)
            return
        try:
            with self.page.context.expect_page(timeout=timeout_ms) as info:
                self.page.locator(selector).first.click(timeout=timeout_ms)
            info.value.wait_for_load_state("load")
        except Exception:
            # No tab arrived. The core runner reports that as the failed
            # check, with a clearer message than a raw timeout.
            pass

    def fill(self, selector, value, timeout_ms=DEFAULT_TIMEOUT_MS):
        self.page.locator(selector).first.fill(value, timeout=timeout_ms)

    def wait_for(self, selector=None, text=None, timeout_ms=DEFAULT_TIMEOUT_MS):
        try:
            if selector:
                self.page.locator(selector).first.wait_for(
                    state="visible", timeout=timeout_ms)
            else:
                self.page.get_by_text(text).first.wait_for(
                    state="visible", timeout=timeout_ms)
            return True
        except Exception:
            return False

    def text_present(self, text):
        body = self.page.evaluate(
            "() => document.body ? document.body.innerText : ''")
        return text in body

    def candidates(self):
        return self.page.evaluate(_CANDIDATES_JS)

    def click_candidate(self, candidate, timeout_ms=DEFAULT_TIMEOUT_MS,
                        expect_new_tab=False):
        self.click(candidate["selector"], timeout_ms,
                   expect_new_tab=expect_new_tab)

    def fill_candidate(self, candidate, value, timeout_ms=DEFAULT_TIMEOUT_MS):
        self.fill(candidate["selector"], value, timeout_ms)

    def page_count(self):
        return len(self.page.context.pages)

    def adopt_newest_page(self):
        self.page = self.page.context.pages[-1]
        self.page.wait_for_load_state("load")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run a deterministic browser flow. Stops at the first "
                    "failed check, and stops for a person at any sign-in, "
                    "payment, or CAPTCHA marker.")
    parser.add_argument("flow", help="flow JSON file")
    parser.add_argument("--url", help="start URL, overrides the flow's start_url")
    parser.add_argument("--log", help="JSONL log path (default: stdout only summary)")
    parser.add_argument("--fallback-answers",
                        help="JSON file of stub fallback answers keyed by step id")
    parser.add_argument("--headed", action="store_true",
                        help="show the browser window")
    args = parser.parse_args(argv)

    with open(args.flow, encoding="utf-8") as fh:
        flow = validate_flow(json.load(fh))
    start_url = args.url or flow.get("start_url")
    if not start_url:
        parser.error("no start URL: pass --url or set start_url in the flow")
    fallback = StubFallback.from_file(args.fallback_answers) \
        if args.fallback_answers else None
    logger = JsonlLogger(args.log)

    from playwright.sync_api import sync_playwright

    launch_kwargs = {"headless": not args.headed}
    executable = os.environ.get("BROWSER_DRIVER_CHROME")
    if executable:
        launch_kwargs["executable_path"] = executable
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch_kwargs)
        try:
            page = browser.new_page()
            page.goto(start_url)
            result = run_flow(flow, PlaywrightPage(page),
                              fallback=fallback, log=logger)
        finally:
            browser.close()
            logger.close()
    print(json.dumps({
        "status": result.status, "reason": result.reason,
        "failed_step_id": result.failed_step_id,
        "script_steps": result.script_steps,
        "model_steps": result.model_steps,
        "fallback_calls": result.fallback_calls,
        "seconds": result.seconds,
    }, indent=2))
    return {"ok": 0, "failed": 1, "needs_person": 2}[result.status]


if __name__ == "__main__":
    sys.exit(main())
