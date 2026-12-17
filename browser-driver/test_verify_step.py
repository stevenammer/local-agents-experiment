"""Fixture tests for verify_step; they don't touch the network.

Every name, address, and secret below is made up. Each self.check
call is one fixture step, so the UNKNOWN steps can be counted: the
url_changed, navigate-default, canvas click, unsupported selector,
opaque text, and mixed-expect cases are the ones that shouldn't be
decidable from static HTML, and the rest shouldn't come back UNKNOWN.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from verify_step import NOT_VERIFIED, UNKNOWN, VERIFIED, main, verify_step


def page(body, url=None):
    """Wrap a body fragment; a URL is only added if one's given."""
    marker = ' data-url="%s"' % url if url else ""
    return "<html><body%s>%s</body></html>" % (marker, body)


class VerifyStepTests(unittest.TestCase):
    """Check each verdict path; failures shouldn't hide behind passes."""

    def check(self, before, after, action):
        """Run one fixture step so calls are easy to count."""
        return verify_step(before, after, action)

    def test_url_changed_passes(self):
        """A recorded URL change should verify a navigate step."""
        result = self.check(
            page("<h1>Zorblax home</h1>", "https://example.test/home"),
            page("<h1>Zorblax orders</h1>", "https://example.test/orders"),
            {"kind": "navigate", "target": "/orders",
             "expect": ["url_changed"]})
        self.assertEqual(result.status, VERIFIED)

    def test_url_changed_fails_when_same(self):
        """The same recorded URL shouldn't pass as a change."""
        result = self.check(
            page("<h1>Zorblax home</h1>", "https://example.test/home"),
            page("<h1>Zorblax home again</h1>", "https://example.test/home"),
            {"kind": "navigate", "expect": [{"check": "url_changed"}]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertEqual(result.failing_check, "url_changed")

    def test_url_changed_unknown_without_recorded_url(self):
        """Static HTML without a URL can't prove navigation happened."""
        result = self.check(
            page("<h1>Zorblax home</h1>"),
            page("<h1>Zorblax orders</h1>"),
            {"kind": "navigate", "expect": ["url_changed"]})
        self.assertEqual(result.status, UNKNOWN)
        self.assertEqual(result.unknown_check, "url_changed")

    def test_text_appears_passes(self):
        """New visible text should satisfy text_appears."""
        result = self.check(
            page("<p>Pick a sprocket</p>"),
            page("<p>Pick a sprocket</p><p>Welcome back, Mira</p>"),
            {"kind": "click", "target": "Sign in",
             "expect": ["text_appears:Welcome back, Mira"]})
        self.assertEqual(result.status, VERIFIED)

    def test_text_appears_fails_when_absent(self):
        """Missing text on a readable page isn't a maybe."""
        result = self.check(
            page("<p>Pick a sprocket</p>"),
            page("<p>Still picking</p>"),
            {"kind": "click",
             "expect": [{"check": "text_appears", "text": "Welcome back"}]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertIn("text_appears", result.failing_check)

    def test_text_appears_fails_when_already_present(self):
        """Text that was already there doesn't prove it appeared."""
        result = self.check(
            page("<p>Welcome back, Mira</p>"),
            page("<p>Welcome back, Mira</p><p>One more thing</p>"),
            {"kind": "click", "expect": ['text_appears "Welcome back, Mira"']})
        self.assertEqual(result.status, NOT_VERIFIED)

    def test_text_appears_ignores_case_and_spacing(self):
        """Snapshot whitespace shouldn't defeat a text check."""
        result = self.check(
            page("<p>Loading the gizmo</p>"),
            page("<p>Order\n   CONFIRMED   today</p>"),
            {"kind": "click",
             "expect": [{"check": "text_appears", "text": "order confirmed"}]})
        self.assertEqual(result.status, VERIFIED)

    def test_text_gone_passes(self):
        """A spinner message that vanished should pass text_gone."""
        result = self.check(
            page("<p>Loading the gizmo</p><p>Please wait</p>"),
            page("<p>Gizmo ready</p>"),
            {"kind": "click",
             "expect": [{"check": "text_gone", "text": "Loading the gizmo"}]})
        self.assertEqual(result.status, VERIFIED)

    def test_text_gone_fails_when_still_present(self):
        """Text that's still visible hasn't gone anywhere."""
        result = self.check(
            page("<p>Loading the gizmo</p>"),
            page("<p>Loading the gizmo</p><p>Almost there</p>"),
            {"kind": "click", "expect": ["text_gone:Loading the gizmo"]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertIn("text_gone", result.failing_check)

    def test_field_value_passes(self):
        """A field holding the expected value should verify."""
        result = self.check(
            page('<label for="email">Email</label>'
                 '<input id="email" name="email" value="">'),
            page('<label for="email">Email</label>'
                 '<input id="email" name="email" '
                 'value="mira@example.test">'),
            {"kind": "fill", "target": "#email",
             "value": "mira@example.test",
             "expect": [{"check": "field_value", "target": "#email",
                         "value": "mira@example.test"}]})
        self.assertEqual(result.status, VERIFIED)

    def test_field_value_fails_with_wrong_value(self):
        """A different value shouldn't pass, and the detail can say so."""
        result = self.check(
            page('<input id="city" name="city" value="">'),
            page('<input id="city" name="city" value="Exampleton">'),
            {"kind": "fill", "target": "#city", "value": "Sampleville",
             "expect": ["field_value"]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertIn("Exampleton", str(result))
        self.assertIn("Sampleville", str(result))

    def test_field_value_fails_when_field_missing(self):
        """A missing field on a readable page is a definite failure."""
        result = self.check(
            page("<p>Tell us about your gizmo</p>"),
            page("<p>Thanks, that's all we need</p>"),
            {"kind": "fill", "target": "#nickname", "value": "Sprock",
             "expect": ["field_value"]})
        self.assertEqual(result.status, NOT_VERIFIED)

    def test_element_appears_passes_by_id(self):
        """A new banner element should satisfy element_appears."""
        result = self.check(
            page("<p>Your cart is empty</p>"),
            page('<p>Your cart is empty</p>'
                 '<div id="saved-banner">Saved for later</div>'),
            {"kind": "click",
             "expect": [{"check": "element_appears",
                         "target": "#saved-banner"}]})
        self.assertEqual(result.status, VERIFIED)

    def test_element_appears_passes_by_class_and_text(self):
        """Class selectors and plain text targets should both work."""
        by_class = self.check(
            page("<p>Checkout</p>"),
            page('<p>Checkout</p><div class="notice is-new">Heads up</div>'),
            {"kind": "click", "expect": ["element_appears:.notice"]})
        by_text = self.check(
            page("<p>Checkout</p>"),
            page("<p>Checkout</p><button>Apply coupon</button>"),
            {"kind": "click", "expect": ["element_appears:Apply coupon"]})
        self.assertEqual(by_class.status, VERIFIED)
        self.assertEqual(by_text.status, VERIFIED)

    def test_element_appears_fails_when_absent(self):
        """No banner on a readable page shouldn't pass."""
        result = self.check(
            page("<p>Your cart is empty</p>"),
            page("<p>Your cart is still empty</p>"),
            {"kind": "click", "expect": ["element_appears:#saved-banner"]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertIn("element_appears", result.failing_check)

    def test_element_appears_fails_when_already_present(self):
        """An element that was already visible didn't just appear."""
        result = self.check(
            page('<div id="saved-banner">Saved</div><p>Cart</p>'),
            page('<div id="saved-banner">Saved</div><p>Cart updated</p>'),
            {"kind": "click", "expect": ["element_appears:#saved-banner"]})
        self.assertEqual(result.status, NOT_VERIFIED)

    def test_hidden_element_does_not_count_as_appeared(self):
        """A display:none element isn't visible, so it hasn't appeared."""
        result = self.check(
            page("<p>Checkout</p>"),
            page('<p>Checkout</p><div id="secret-note" '
                 'style="display:none">Hidden note</div>'),
            {"kind": "click", "expect": ["element_appears:#secret-note"]})
        self.assertEqual(result.status, NOT_VERIFIED)

    def test_click_default_passes_on_visible_change(self):
        """With no expect list, a click needs any visible change."""
        result = self.check(
            page("<button>Show details</button>"),
            page("<button>Hide details</button><p>Gizmo weighs 3 pebbles</p>"),
            {"kind": "click", "target": "Show details"})
        self.assertEqual(result.status, VERIFIED)

    def test_click_default_fails_without_visible_change(self):
        """An unchanged readable page shouldn't verify a click."""
        result = self.check(
            page("<button>Show details</button><p>Nothing yet</p>"),
            page("<button>Show details</button><p>Nothing yet</p>"),
            {"kind": "click", "target": "Show details"})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertEqual(result.failing_check, "visible_change")

    def test_fill_default_uses_label_text_target(self):
        """A fill aimed at a label should land on its field."""
        result = self.check(
            page('<label for="full-name">Full name</label>'
                 '<input id="full-name" name="full-name" value="">'),
            page('<label for="full-name">Full name</label>'
                 '<input id="full-name" name="full-name" '
                 'value="Mira Example">'),
            {"kind": "fill", "target": "Full name", "value": "Mira Example"})
        self.assertEqual(result.status, VERIFIED)

    def test_selector_variants_find_fields(self):
        """Attribute, placeholder, and tag.class targets should resolve."""
        by_attr = self.check(
            page('<input name="coupon" value="">'),
            page('<input name="coupon" value="SPROCKET10">'),
            {"kind": "fill", "target": "input[name=coupon]",
             "value": "SPROCKET10"})
        by_placeholder = self.check(
            page('<input id="q" placeholder="Search gizmos" value="">'),
            page('<input id="q" placeholder="Search gizmos" value="widget">'),
            {"kind": "fill", "target": "placeholder=Search gizmos",
             "value": "widget"})
        by_tag_class = self.check(
            page('<textarea class="notes big"></textarea>'),
            page('<textarea class="notes big">Leave by the gate</textarea>'),
            {"kind": "fill", "target": "textarea.notes",
             "value": "Leave by the gate"})
        self.assertEqual(by_attr.status, VERIFIED)
        self.assertEqual(by_placeholder.status, VERIFIED)
        self.assertEqual(by_tag_class.status, VERIFIED)

    def test_navigate_default_passes_with_recorded_urls(self):
        """Navigate defaults to url_changed when URLs are recorded."""
        result = self.check(
            page("<h1>Home</h1>", "https://example.test/"),
            page("<h1>Orders</h1>", "https://example.test/orders"),
            {"kind": "navigate", "target": "https://example.test/orders"})
        self.assertEqual(result.status, VERIFIED)

    def test_navigate_default_unknown_without_urls(self):
        """Without recorded URLs, navigate can't be verified by code."""
        result = self.check(
            page("<h1>Home</h1>"),
            page("<h1>Orders</h1>"),
            {"kind": "navigate", "target": "Orders"})
        self.assertEqual(result.status, UNKNOWN)

    def test_canvas_click_is_unknown(self):
        """A canvas-only page can't tell us whether a click did anything."""
        result = self.check(
            page('<canvas id="game"></canvas>'),
            page('<canvas id="game"></canvas>'),
            {"kind": "click", "target": "#game"})
        self.assertEqual(result.status, UNKNOWN)
        self.assertEqual(result.unknown_check, "visible_change")

    def test_opaque_text_appears_is_unknown(self):
        """Text drawn on a canvas wouldn't appear in the HTML at all."""
        result = self.check(
            page('<canvas id="game"></canvas>'),
            page('<canvas id="game"></canvas>'),
            {"kind": "click",
             "expect": [{"check": "text_appears", "text": "You win"}]})
        self.assertEqual(result.status, UNKNOWN)

    def test_unsupported_selector_is_unknown(self):
        """Complex CSS isn't evaluated, so it shouldn't guess a verdict."""
        result = self.check(
            page("<div><span>One</span></div>"),
            page("<div><span>One</span><span>Two</span></div>"),
            {"kind": "click",
             "expect": [{"check": "element_appears",
                         "target": "div > span:nth-child(2)"}]})
        self.assertEqual(result.status, UNKNOWN)

    def test_password_field_passes_without_printing_value(self):
        """A matching password verifies as SET and never shows itself."""
        secret = "made-up-password-123"
        result = self.check(
            page('<label for="pw">Password</label>'
                 '<input id="pw" type="password" value="">'),
            page('<label for="pw">Password</label>'
                 '<input id="pw" type="password" value="%s">' % secret),
            {"kind": "fill", "target": "Password", "value": secret})
        self.assertEqual(result.status, VERIFIED)
        self.assertIn("SET", str(result))
        self.assertNotIn(secret, str(result))
        self.assertNotIn(secret, json.dumps(result.to_dict()))

    def test_password_field_fails_without_printing_values(self):
        """A wrong or empty password reports SET or EMPTY, nothing more."""
        secret = "made-up-password-123"
        wrong = self.check(
            page('<input id="pw" type="password" value="">'),
            page('<input id="pw" type="password" value="other-made-up">'),
            {"kind": "fill", "target": "#pw", "value": secret})
        empty = self.check(
            page('<input id="pw" type="password" value="">'),
            page('<input id="pw" type="password" value="">'),
            {"kind": "fill", "target": "#pw", "value": secret})
        self.assertEqual(wrong.status, NOT_VERIFIED)
        self.assertIn("SET", str(wrong))
        self.assertNotIn(secret, str(wrong))
        self.assertNotIn("other-made-up", str(wrong))
        self.assertEqual(empty.status, NOT_VERIFIED)
        self.assertIn("EMPTY", str(empty))
        self.assertNotIn(secret, str(empty))

    def test_card_and_one_time_code_fields_are_masked(self):
        """Card and one-time-code values shouldn't print either."""
        card = "1234 5678 9012 3456"
        code = "246810"
        card_result = self.check(
            page('<label for="cc">Card number</label>'
                 '<input id="cc" name="cc-number" '
                 'autocomplete="cc-number" value="">'),
            page('<label for="cc">Card number</label>'
                 '<input id="cc" name="cc-number" '
                 'autocomplete="cc-number" value="%s">' % card),
            {"kind": "fill", "target": "Card number", "value": card})
        code_result = self.check(
            page('<label for="otp">One-time code</label>'
                 '<input id="otp" name="otp" '
                 'autocomplete="one-time-code" value="">'),
            page('<label for="otp">One-time code</label>'
                 '<input id="otp" name="otp" '
                 'autocomplete="one-time-code" value="%s">' % code),
            {"kind": "fill", "target": "One-time code", "value": code})
        self.assertEqual(card_result.status, VERIFIED)
        self.assertEqual(code_result.status, VERIFIED)
        self.assertNotIn(card, str(card_result))
        self.assertNotIn(code, str(code_result))
        self.assertIn("SET", str(card_result))
        self.assertIn("SET", str(code_result))

    def test_multiple_expect_checks_all_must_pass(self):
        """One failing check should fail the step and be named."""
        result = self.check(
            page("<p>Loading the gizmo</p>"),
            page("<p>Gizmo ready</p>"),
            {"kind": "click", "expect": [
                {"check": "text_gone", "text": "Loading the gizmo"},
                {"check": "text_appears", "text": "Order confirmed"},
            ]})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertIn("text_appears", result.failing_check)
        self.assertTrue(str(result).startswith(NOT_VERIFIED))

    def test_unknown_plus_pass_is_unknown(self):
        """A pass plus an undecidable check shouldn't claim VERIFIED."""
        result = self.check(
            page("<p>Home</p>"),
            page("<p>Home</p><p>Welcome back</p>"),
            {"kind": "click", "expect": [
                {"check": "text_appears", "text": "Welcome back"},
                "url_changed",
            ]})
        self.assertEqual(result.status, UNKNOWN)
        self.assertEqual(result.unknown_check, "url_changed")

    def test_cli_verified_exit_code_and_masking(self):
        """The CLI shouldn't print a password or return a failure code."""
        secret = "made-up-cli-password"
        with tempfile.TemporaryDirectory() as folder:
            before = Path(folder) / "before.html"
            after = Path(folder) / "after.html"
            action = Path(folder) / "action.json"
            before.write_text(
                page('<input id="pw" type="password" value="">'),
                encoding="utf-8")
            after.write_text(
                page('<input id="pw" type="password" value="%s">' % secret),
                encoding="utf-8")
            action.write_text(json.dumps(
                {"kind": "fill", "target": "#pw", "value": secret}),
                encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                code = main([str(before), str(after), str(action)])
        self.assertEqual(code, 0)
        self.assertTrue(output.getvalue().startswith(VERIFIED))
        self.assertNotIn(secret, output.getvalue())



class ActionUrlTests(unittest.TestCase):
    """before_url and after_url in the action decide url_changed.

    Comparison is exact after stripping whitespace, so a trailing slash
    counts as a change. The two fields must come as a pair: only one of
    them is UNKNOWN, even if a snapshot records the other side.
    """

    def test_navigate_with_both_action_urls_different_verifies(self):
        """No recorded snapshot URLs are needed when the action has both."""
        result = verify_step(
            page("<h1>Home</h1>"), page("<h1>Orders</h1>"),
            {"kind": "navigate", "target": "Orders",
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/orders"})
        self.assertEqual(result.status, VERIFIED)
        self.assertIsNone(result.failing_check)
        self.assertIsNone(result.unknown_check)

    def test_navigate_with_both_action_urls_equal_fails(self):
        """The same URL on both sides is a definite non-navigation."""
        result = verify_step(
            page("<h1>Home</h1>"), page("<h1>Home again</h1>"),
            {"kind": "navigate", "target": "Home",
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/home"})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertEqual(result.failing_check, "url_changed")

    def test_explicit_url_changed_expect_uses_action_urls(self):
        """An explicit url_changed expect reads the action URLs too."""
        result = verify_step(
            page("<h1>Home</h1>"), page("<h1>Orders</h1>"),
            {"kind": "click", "expect": ["url_changed"],
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/orders"})
        self.assertEqual(result.status, VERIFIED)

    def test_only_before_url_is_unknown(self):
        """One action URL never mixes with a recorded snapshot URL."""
        result = verify_step(
            page("<h1>Home</h1>"),
            page("<h1>Orders</h1>", "https://example.test/orders"),
            {"kind": "navigate", "target": "Orders",
             "before_url": "https://example.test/home"})
        self.assertEqual(result.status, UNKNOWN)
        self.assertEqual(result.unknown_check, "url_changed")

    def test_only_after_url_is_unknown(self):
        """The pair rule holds whichever side is missing."""
        result = verify_step(
            page("<h1>Home</h1>", "https://example.test/home"),
            page("<h1>Orders</h1>"),
            {"kind": "navigate", "target": "Orders",
             "after_url": "https://example.test/orders"})
        self.assertEqual(result.status, UNKNOWN)
        self.assertEqual(result.unknown_check, "url_changed")

    def test_trailing_slash_counts_as_a_change(self):
        """Exact comparison: a trailing slash is a different URL."""
        result = verify_step(
            page("<h1>Orders</h1>"), page("<h1>Orders</h1>"),
            {"kind": "navigate", "target": "Orders",
             "before_url": "https://example.test/orders",
             "after_url": "https://example.test/orders/"})
        self.assertEqual(result.status, VERIFIED)

    def test_surrounding_whitespace_is_stripped_before_compare(self):
        """Padding alone does not fake a navigation."""
        result = verify_step(
            page("<h1>Home</h1>"), page("<h1>Home</h1>"),
            {"kind": "navigate", "target": "Home",
             "before_url": "  https://example.test/home  ",
             "after_url": "https://example.test/home"})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertEqual(result.failing_check, "url_changed")

    def test_action_urls_win_over_snapshot_urls(self):
        """Recorded snapshot URLs do not override the action pair."""
        changed = verify_step(
            page("<h1>Home</h1>", "https://example.test/home"),
            page("<h1>Home</h1>", "https://example.test/home"),
            {"kind": "navigate", "target": "Orders",
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/orders"})
        same = verify_step(
            page("<h1>Home</h1>", "https://example.test/home"),
            page("<h1>Orders</h1>", "https://example.test/orders"),
            {"kind": "navigate", "target": "Home",
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/home"})
        self.assertEqual(changed.status, VERIFIED)
        self.assertEqual(same.status, NOT_VERIFIED)

    def test_destination_mismatch_still_fails(self):
        """Changing to the wrong place is not a verified navigation."""
        result = verify_step(
            page("<h1>Home</h1>"), page("<h1>Cart</h1>"),
            {"kind": "navigate", "target": "https://example.test/orders",
             "before_url": "https://example.test/home",
             "after_url": "https://example.test/cart"})
        self.assertEqual(result.status, NOT_VERIFIED)
        self.assertEqual(result.failing_check, "url_changed")

    def test_cli_action_json_urls_decide_exit_code(self):
        """The CLI reads before_url and after_url from the action JSON."""
        with tempfile.TemporaryDirectory() as folder:
            before = Path(folder) / "before.html"
            after = Path(folder) / "after.html"
            action = Path(folder) / "action.json"
            before.write_text(page("<h1>Home</h1>"), encoding="utf-8")
            after.write_text(page("<h1>Orders</h1>"), encoding="utf-8")
            codes = []
            for after_url in ("https://example.test/orders",
                              "https://example.test/home"):
                action.write_text(json.dumps(
                    {"kind": "navigate", "target": "Orders",
                     "before_url": "https://example.test/home",
                     "after_url": after_url}), encoding="utf-8")
                output = io.StringIO()
                with redirect_stdout(output):
                    codes.append(main([str(before), str(after), str(action)]))
        self.assertEqual(codes, [0, 1])

if __name__ == "__main__":
    unittest.main()
