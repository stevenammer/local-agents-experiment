"""Tests for runner.py.

Core logic tests run against a fake page and need nothing installed.
Fixture tests run against fixture_q66.html in a real browser when
Playwright is importable; otherwise they skip and say why. Set
BROWSER_DRIVER_CHROME to a Chromium executable path to reuse a cached
browser binary instead of downloading one.
"""

import os
import unittest
from pathlib import Path

import runner
from runner import FlowError, JsonlLogger, StubFallback, detect_stop, run_flow, validate_flow

HERE = Path(__file__).resolve().parent
FIXTURE_URL = (HERE / "fixture_q66.html").as_uri()


def step(step_id, action, expect, **extra):
    base = {"id": step_id, "goal": f"do {step_id}", "action": action, "expect": expect}
    base.update(extra)
    return base


class FakePage:
    """In-memory page implementing the runner's page interface."""

    def __init__(self):
        self._url = "https://example.invalid/start"
        self.visible = {"#go", "#name"}
        self.existing = {"#go", "#name", "#hidden-item"}
        self.covered = set()
        self.texts = {"Ready"}
        self.clicked = []
        self.filled = {}
        self.effects = {}
        self.snapshot_overrides = {}
        self.candidate_list = [
            {"text": "Go", "role": "button", "tag": "button",
             "position": {"x": 10, "y": 10}, "selector": "#go"},
            {"text": "Name", "role": "textbox", "tag": "input",
             "position": {"x": 10, "y": 40}, "selector": "#name"},
        ]
        self.pages = 1

    def url(self):
        return self._url

    def snapshot(self):
        snap = {
            "url": self._url, "title": "Fake", "text": "Ready",
            "has_visible_password": False, "has_username_field": False,
            "has_card_field": False, "has_captcha_widget": False,
            "frame_urls": [],
        }
        snap.update(self.snapshot_overrides)
        return snap

    def exists(self, selector):
        return selector in self.existing

    def is_visible(self, selector):
        return selector in self.visible

    def is_covered(self, selector):
        return selector in self.covered

    def click(self, selector, timeout_ms=5000, expect_new_tab=False):
        self.clicked.append(selector)
        effect = self.effects.get(selector)
        if effect:
            effect(self)

    def fill(self, selector, value, timeout_ms=5000):
        self.filled[selector] = value

    def wait_for(self, selector=None, text=None, timeout_ms=5000):
        if selector:
            return selector in self.visible
        return text in self.texts

    def text_present(self, text):
        return text in self.texts

    def candidates(self):
        return list(self.candidate_list)

    def click_candidate(self, candidate, timeout_ms=5000, expect_new_tab=False):
        self.click(candidate["selector"], timeout_ms,
                   expect_new_tab=expect_new_tab)

    def fill_candidate(self, candidate, value, timeout_ms=5000):
        self.fill(candidate["selector"], value, timeout_ms)

    def page_count(self):
        return self.pages

    def adopt_newest_page(self):
        self._url = "https://example.invalid/copy"


class ValidationTests(unittest.TestCase):
    def test_valid_flow_passes(self):
        flow = {"name": "t", "steps": [
            step("a", "click", {"text_present": "Ready"}, selector="#go")]}
        self.assertIs(validate_flow(flow), flow)

    def test_malformed_steps_rejected(self):
        bad_flows = [
            {"steps": []},
            {"steps": [{"id": "a", "goal": "g", "action": "click",
                        "selector": "#go"}]},  # no expect check
            {"steps": [step("a", "teleport", {"text_present": "x"}, selector="#go")]},
            {"steps": [step("a", "click", {"text_present": "x"})]},  # no selector
            {"steps": [step("a", "fill", {"text_present": "x"}, selector="#name")]},
            {"steps": [step("a", "wait_for", {"text_present": "x"},
                            selector="#go", text="Ready")]},  # both, not one
            {"steps": [step("a", "click", {"vibes": "good"}, selector="#go")]},
            {"steps": [step("a", "click", {"text_present": "x"}, selector="#go",
                            surprise=True)]},
            {"steps": [step("a", "click", {"text_present": "x"}, selector="#go"),
                       step("a", "click", {"text_present": "x"}, selector="#go")]},
        ]
        for flow in bad_flows:
            with self.subTest(flow=flow):
                with self.assertRaises(FlowError):
                    validate_flow(flow)

    def test_password_selector_rejected(self):
        flow = {"steps": [step("a", "fill", {"text_present": "x"},
                               selector="#password", value="hunter2")]}
        with self.assertRaises(FlowError):
            validate_flow(flow)


class StopDetectionTests(unittest.TestCase):
    def snap(self, **over):
        base = {"url": "https://example.invalid/", "title": "", "text": "",
                "has_visible_password": False, "has_username_field": False,
                "has_card_field": False, "has_captcha_widget": False,
                "frame_urls": []}
        base.update(over)
        return base

    def test_password_field_stops(self):
        self.assertIn("sign_in", detect_stop(self.snap(has_visible_password=True)))

    def test_header_sign_in_link_alone_does_not_stop(self):
        self.assertEqual(detect_stop(self.snap(text="Home Sign in About")), [])

    def test_login_url_with_username_stops(self):
        kinds = detect_stop(self.snap(url="https://example.invalid/login",
                                      has_username_field=True))
        self.assertIn("sign_in", kinds)

    def test_payment_and_captcha_markers(self):
        self.assertIn("payment", detect_stop(self.snap(has_card_field=True)))
        self.assertIn("payment", detect_stop(
            self.snap(text="Card number CVV Expiry")))
        self.assertIn("captcha", detect_stop(
            self.snap(text="Please verify you are human")))
        self.assertIn("captcha", detect_stop(
            self.snap(frame_urls=["https://www.google.com/recaptcha/api2/anchor"])))


class FakePageRunTests(unittest.TestCase):
    def test_happy_path_counts_script_steps(self):
        page = FakePage()
        page.effects["#go"] = lambda p: p.texts.add("Done")
        flow = {"name": "t", "steps": [
            step("fill-name", "fill", {"selector_visible": "#go"},
                 selector="#name", value="Ada"),
            step("go", "click", {"text_present": "Done"}, selector="#go"),
            step("check", "expect", {"url_contains": "start"}),
        ]}
        logger = JsonlLogger()
        result = run_flow(flow, page, log=logger)
        self.assertEqual(result.status, "ok")
        self.assertEqual((result.script_steps, result.model_steps), (3, 0))
        self.assertEqual(page.filled, {"#name": "Ada"})
        events = [r["event"] for r in logger.records]
        self.assertEqual(events, ["run_start", "step", "step", "step", "run_end"])

    def test_stops_at_first_failed_check(self):
        page = FakePage()
        flow = {"steps": [
            step("go", "click", {"text_present": "Never appears"}, selector="#go"),
            step("later", "click", {"text_present": "Ready"}, selector="#go"),
        ]}
        result = run_flow(flow, page, log=JsonlLogger())
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failed_step_id, "go")
        self.assertEqual(page.clicked, ["#go"])  # the later step never ran

    def test_hidden_item_revealed_by_script(self):
        page = FakePage()
        page.effects["#go"] = lambda p: p.visible.add("#hidden-item")
        page.effects["#hidden-item"] = lambda p: p.texts.add("Opened")
        flow = {"steps": [
            step("pick", "click", {"text_present": "Opened"},
                 selector="#hidden-item", if_hidden_click="#go"),
        ]}
        result = run_flow(flow, page, log=JsonlLogger())
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.model_steps, 0)
        self.assertEqual(page.clicked, ["#go", "#hidden-item"])

    def test_covered_target_dismissed_by_script(self):
        page = FakePage()
        page.visible.add("#popup-close")
        page.existing.add("#popup-close")
        page.covered.add("#go")
        page.effects["#popup-close"] = lambda p: p.covered.discard("#go")
        page.effects["#go"] = lambda p: p.texts.add("Done")
        flow = {"dismiss_selectors": ["#popup-close"], "steps": [
            step("go", "click", {"text_present": "Done"}, selector="#go"),
        ]}
        result = run_flow(flow, page, log=JsonlLogger())
        self.assertEqual(result.status, "ok")
        self.assertEqual(page.clicked, ["#popup-close", "#go"])

    def test_fallback_index_pick_is_logged_with_page_state(self):
        page = FakePage()
        page.effects["#go"] = lambda p: p.texts.add("Done")
        flow = {"steps": [
            step("go", "click", {"text_present": "Done"}, selector="#renamed-go"),
        ]}
        logger = JsonlLogger()
        result = run_flow(flow, page, fallback=StubFallback({"go": 0}), log=logger)
        self.assertEqual(result.status, "ok")
        self.assertEqual((result.script_steps, result.model_steps), (0, 1))
        calls = [r for r in logger.records if r["event"] == "fallback_call"]
        self.assertEqual(len(calls), 1)
        call = calls[0]
        self.assertEqual(call["answer"], 0)
        self.assertEqual(call["chosen_selector"], "#go")
        self.assertEqual(call["page_state"]["url"], "https://example.invalid/start")
        self.assertIn("Ready", call["page_state"]["text_excerpt"])
        # The model-facing candidate list carries no selectors.
        for candidate in call["candidates"]:
            self.assertEqual(set(candidate), {"index", "text", "role", "position"})

    def test_fallback_none_stops_the_run(self):
        page = FakePage()
        flow = {"steps": [
            step("go", "click", {"text_present": "Done"}, selector="#renamed-go"),
        ]}
        result = run_flow(flow, page, fallback=StubFallback({"go": "NONE"}),
                          log=JsonlLogger())
        self.assertEqual(result.status, "failed")
        self.assertEqual(page.clicked, [])

    def test_sign_in_marker_stops_for_a_person(self):
        page = FakePage()
        page.snapshot_overrides = {"has_visible_password": True}
        flow = {"steps": [
            step("go", "click", {"text_present": "Ready"}, selector="#go"),
        ]}
        result = run_flow(flow, page, log=JsonlLogger())
        self.assertEqual(result.status, "needs_person")
        self.assertEqual(page.clicked, [])

    def test_undeclared_new_tab_stops(self):
        page = FakePage()
        page.effects["#go"] = lambda p: setattr(p, "pages", 2)
        flow = {"steps": [
            step("go", "click", {"text_present": "Ready"}, selector="#go"),
        ]}
        result = run_flow(flow, page, log=JsonlLogger())
        self.assertEqual(result.status, "failed")
        self.assertIn("new tab", result.reason)


def _playwright_available():
    try:
        import playwright.sync_api  # noqa: F401
        return True, ""
    except Exception as exc:
        return False, f"Playwright isn't importable here: {exc}"


PW_OK, PW_WHY = _playwright_available()
CHROME = os.environ.get("BROWSER_DRIVER_CHROME") or str(
    Path.home() / ".cache/ms-playwright/chromium_headless_shell-1234"
    / "chrome-headless-shell-linux64/chrome-headless-shell")


@unittest.skipUnless(PW_OK, PW_WHY)
class FixtureBrowserTests(unittest.TestCase):
    """Real browser, local fixture page only. No real sites, no accounts."""

    def setUp(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        kwargs = {"headless": True}
        if Path(CHROME).exists():
            kwargs["executable_path"] = CHROME
        self.browser = self._pw.chromium.launch(**kwargs)
        self.page = self.browser.new_page()
        self.page.goto(FIXTURE_URL)
        self.adapter = runner.PlaywrightPage(self.page)

    def tearDown(self):
        self.browser.close()
        self._pw.stop()

    def test_happy_path_click_fill_expect_and_popup(self):
        flow = {"name": "fixture happy path",
                "dismiss_selectors": ["#popup-close"],
                "steps": [
                    step("open-menu", "click",
                         {"selector_visible": "#menu-item"}, selector="#menu-btn"),
                    step("open-panel", "click",
                         {"text_present": "Panel ready"}, selector="#menu-item"),
                    step("fill-name", "fill",
                         {"selector_visible": "#save-btn"},
                         selector="#name-input", value="Ada"),
                    step("save", "click",
                         {"text_present": "Saved: Ada"}, selector="#save-btn"),
                    step("covered", "click",
                         {"text_present": "Covered clicked"},
                         selector="#covered-btn"),
                    step("wait", "wait_for",
                         {"text_present": "Fixture ready"}, text="Fixture ready"),
                ]}
        result = run_flow(flow, self.adapter, log=JsonlLogger())
        self.assertEqual(result.status, "ok", result.reason)
        self.assertEqual((result.script_steps, result.model_steps), (6, 0))

    def test_present_but_hidden_menu_item(self):
        flow = {"steps": [
            step("pick", "click", {"text_present": "Panel ready"},
                 selector="#menu-item", if_hidden_click="#menu-btn"),
        ]}
        result = run_flow(flow, self.adapter, log=JsonlLogger())
        self.assertEqual(result.status, "ok", result.reason)

    def test_new_tab_declared_is_adopted(self):
        flow = {"steps": [
            step("copy", "click", {"url_contains": "copy=1"},
                 selector="#copy-link", opens_new_tab=True),
        ]}
        logger = JsonlLogger()
        result = run_flow(flow, self.adapter, log=logger)
        self.assertEqual(result.status, "ok", result.reason)
        self.assertIn("new_tab_adopted", [r["event"] for r in logger.records])

    def test_sign_in_section_stops_for_a_person(self):
        flow = {"steps": [
            step("show", "click", {"text_present": "Sign in"},
                 selector="#show-signin"),
            step("never", "click", {"text_present": "Fixture ready"},
                 selector="#menu-btn"),
        ]}
        result = run_flow(flow, self.adapter, log=JsonlLogger())
        self.assertEqual(result.status, "needs_person", result.reason)
        self.assertIn("sign_in", result.reason)

    def test_failed_check_stops_before_later_steps(self):
        flow = {"steps": [
            step("open-menu", "click", {"text_present": "No such text"},
                 selector="#menu-btn"),
            step("later", "click", {"text_present": "Panel ready"},
                 selector="#menu-item"),
        ]}
        result = run_flow(flow, self.adapter, log=JsonlLogger())
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failed_step_id, "open-menu")
        self.assertFalse(self.adapter.is_visible("#panel"))

    def test_fallback_stub_index_and_none(self):
        # Visible candidates in document order: Menu, Covered action,
        # Close popup, Copy in new tab, Show sign-in form. Index 0 is Menu.
        flow = {"steps": [
            step("open-menu", "click", {"selector_visible": "#menu-item"},
                 selector="#menu-button-renamed"),
        ]}
        logger = JsonlLogger()
        result = run_flow(flow, self.adapter,
                          fallback=StubFallback({"open-menu": 0}), log=logger)
        self.assertEqual(result.status, "ok", result.reason)
        self.assertEqual(result.model_steps, 1)
        call = [r for r in logger.records if r["event"] == "fallback_call"][0]
        self.assertEqual(call["candidates"][0]["text"], "Menu")
        self.assertIn("fixture_q66.html", call["page_state"]["url"])

        self.page.goto(FIXTURE_URL)
        result = run_flow(flow, self.adapter,
                          fallback=StubFallback({"open-menu": "NONE"}),
                          log=JsonlLogger())
        self.assertEqual(result.status, "failed")
        self.assertFalse(self.adapter.is_visible("#menu-item"))


if __name__ == "__main__":
    unittest.main()
