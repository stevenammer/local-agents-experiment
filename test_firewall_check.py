#!/usr/bin/env python3
"""Tests for firewall_check.py. Run: python3 -m unittest test_firewall_check -v

Every fixture is synthetic and invented for this file. Python 3.10,
standard library only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import firewall_check as fw

HERE = Path(__file__).resolve().parent

TASK = {
    "id": "task-1",
    "code": (
        "def total_price(items, tax_rate):\n"
        "    subtotal = sum(item.price for item in items)\n"
        "    tax = subtotal * tax_rate\n"
        "    return subtotal + tax\n"
    ),
    "commit_message": "fix rounding in the invoice total calculation",
    "symbols": ["total_price", "invoice_total"],
}

CLEAN = {
    "id": "cand-clean",
    "code": (
        "class Stack:\n"
        "    def __init__(self):\n"
        "        self.values = []\n"
        "    def push(self, value):\n"
        "        self.values.append(value)\n"
    ),
    "commit_message": "add a simple stack container type",
    "symbols": ["Stack", "push"],
}


class FirewallTest(unittest.TestCase):
    def test_exact_match_flags_everything(self):
        flags = fw.check_firewall([dict(TASK, id="cand-copy")], [TASK])
        self.assertEqual(len(flags), 1)
        flag = flags[0]
        self.assertEqual(flag["candidate_id"], "cand-copy")
        self.assertEqual(flag["task_id"], "task-1")
        self.assertEqual(flag["reasons"], ["token_overlap",
                                           "shared_symbols",
                                           "shared_phrases"])
        self.assertEqual(flag["token_overlap"], 1.0)
        self.assertEqual(flag["symbol_overlap"], 1.0)
        self.assertEqual(flag["phrase_overlap"], 1.0)
        self.assertEqual(flag["shared_symbols"],
                         ["invoice_total", "total_price"])

    def test_renamed_variables_still_flag(self):
        # Same shape, every name changed. Placeholder normalization
        # makes the token lists identical, so overlap is 1.0 even
        # though symbols and message share nothing.
        renamed = {
            "id": "cand-renamed",
            "code": (
                "def compute_bill(entries, vat):\n"
                "    base = sum(entry.cost for entry in entries)\n"
                "    extra = base * vat\n"
                "    return base + extra\n"
            ),
            "commit_message": "tidy billing helper",
            "symbols": ["compute_bill"],
        }
        flags = fw.check_firewall([renamed], [TASK])
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["reasons"], ["token_overlap"])
        self.assertEqual(flags[0]["token_overlap"], 1.0)
        self.assertEqual(flags[0]["symbol_overlap"], 0.0)
        self.assertEqual(flags[0]["phrase_overlap"], 0.0)

    def test_reordered_lines_still_flag(self):
        # The tax line moved above the subtotal line. Multiset
        # containment does not care about order; placeholder numbers
        # shift a little, so overlap is high but under 1.0.
        reordered = {
            "id": "cand-reordered",
            "code": (
                "def total_price(items, tax_rate):\n"
                "    tax = subtotal * tax_rate\n"
                "    subtotal = sum(item.price for item in items)\n"
                "    return subtotal + tax\n"
            ),
            "commit_message": "reorder two lines",
            "symbols": ["something_else"],
        }
        flags = fw.check_firewall([reordered], [TASK])
        self.assertEqual(len(flags), 1)
        self.assertIn("token_overlap", flags[0]["reasons"])
        self.assertGreaterEqual(flags[0]["token_overlap"], 0.75)
        self.assertLess(flags[0]["token_overlap"], 1.0)

    def test_clean_candidate_does_not_flag(self):
        self.assertEqual(fw.check_firewall([CLEAN], [TASK]), [])

    def test_shared_symbols_alone_flag(self):
        # Unrelated code and message, but both of the task symbols
        # appear: symbol containment 2/2 = 1.0.
        candidate = dict(CLEAN, symbols=["total_price", "invoice_total"])
        flags = fw.check_firewall([candidate], [TASK])
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["reasons"], ["shared_symbols"])
        self.assertEqual(flags[0]["symbol_overlap"], 1.0)

    def test_shared_phrase_alone_flags(self):
        # Candidate message shares the 4-word phrase "rounding in
        # the invoice" plus "fix rounding in the": 2 of the
        # candidate 3 phrases, containment 2/3, over the 0.5 default.
        candidate = dict(
            CLEAN,
            commit_message="fix rounding in the invoice export path")
        flags = fw.check_firewall([candidate], [TASK])
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["reasons"], ["shared_phrases"])
        self.assertIn("rounding in the invoice",
                      flags[0]["shared_phrases"])

    def test_thresholds_are_arguments(self):
        # Raising the token threshold above the reordered score
        # unflags it; lowering it flags even the clean candidate
        # only if the score really reaches it, which it must not
        # at the default.
        reordered = {
            "code": (
                "def total_price(items, tax_rate):\n"
                "    tax = subtotal * tax_rate\n"
                "    subtotal = sum(item.price for item in items)\n"
                "    return subtotal + tax\n"
            ),
        }
        self.assertEqual(
            fw.check_firewall([reordered], [TASK], token_threshold=0.99),
            [])
        self.assertEqual(len(fw.check_firewall(
            [reordered], [TASK], token_threshold=0.5)), 1)
        with self.assertRaises(ValueError):
            fw.check_firewall([CLEAN], [TASK], token_threshold=0)
        with self.assertRaises(ValueError):
            fw.check_firewall([CLEAN], [TASK], symbol_threshold=1.5)

    def test_short_hunks_need_min_tokens(self):
        # A three-token hunk contained in the task would score 1.0,
        # but under the default min_tokens of 8 it is ignored.
        tiny = {"code": "return subtotal + tax"}
        self.assertEqual(fw.check_firewall([tiny], [TASK]), [])
        flags = fw.check_firewall([tiny], [TASK], min_tokens=0)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["token_overlap"], 1.0)

    def test_plain_strings_and_nested_metadata(self):
        candidate = TASK["code"]  # plain string, no metadata at all
        task = {
            "id": "task-2",
            "code": CLEAN["code"],
            "metadata": {
                "commit_message": "fix rounding in the invoice total",
                "symbols": ["total_price"],
            },
        }
        # Code matches TASK but the task here is CLEAN code with
        # TASK-flavored metadata the plain candidate cannot share.
        self.assertEqual(fw.check_firewall([candidate], [task]), [])
        flags = fw.check_firewall([candidate], [TASK])
        self.assertEqual(len(flags), 1)
        self.assertIsNone(flags[0]["candidate_id"])

    def test_empty_inputs(self):
        self.assertEqual(fw.check_firewall([], [TASK]), [])
        self.assertEqual(fw.check_firewall([CLEAN], []), [])
        self.assertEqual(fw.check_firewall([{"code": ""}], [TASK]), [])
        self.assertEqual(fw.check_firewall([{"code": "x = 1"}],
                                           [{"code": ""}]), [])

    def test_multiple_pairs_in_order(self):
        flags = fw.check_firewall(
            [CLEAN, dict(TASK, id="cand-copy")],
            [TASK, dict(CLEAN, id="task-clean")])
        pairs = [(f["candidate_index"], f["task_index"]) for f in flags]
        self.assertEqual(pairs, [(0, 1), (1, 0)])

    def test_normalize_tokens(self):
        tokens = fw.normalize_tokens(
            "def f(x):  # comment\n    return x + 'secret' + 42\n")
        self.assertEqual(tokens, ["def", "id1", "(", "id2", ")", ":",
                                  "return", "id2", "+", "str", "+", "42"])
        # Renaming changes nothing.
        self.assertEqual(
            fw.normalize_tokens("def g(y):\n    return y + 'other' + 42\n"),
            tokens)
        with self.assertRaises(ValueError):
            fw.normalize_tokens(None)

    def test_containment_and_phrases(self):
        # Shared multiset {a, b} over the smaller count 3 is 2/3.
        self.assertAlmostEqual(fw.containment(["a", "b", "c"],
                                              ["a", "b", "d", "e"]),
                               2 / 3, places=12)
        self.assertEqual(fw.containment([], ["a"]), 0.0)
        self.assertEqual(fw.message_phrases("Fix the Bug"),
                         ["fix the bug"])
        self.assertEqual(fw.message_phrases("one two three four five"),
                         ["one two three four", "two three four five"])
        self.assertEqual(fw.message_phrases(""), [])

    def test_no_em_or_en_dashes(self):
        for name in ("firewall_check.py", "test_firewall_check.py"):
            text = (HERE / name).read_text(encoding="utf-8")
            self.assertNotIn(chr(8212), text, f"em dash in {name}")
            self.assertNotIn(chr(8211), text, f"en dash in {name}")


if __name__ == "__main__":
    unittest.main()
