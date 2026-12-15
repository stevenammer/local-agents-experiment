#!/usr/bin/env python3
"""Tests for winrule_table.py. Run: python3 -m unittest test_winrule_table -v

The expected cells below are hand-checked, not copied from the
module's output. The reasoning each time: b counts tasks A passes
and K fails, c counts the opposite, the pass counts force
b - c = a - k, and c can't exceed the tasks A fails (14 - a) or the
tasks K passes (k). The p-value for a split is P(X >= b) with
X ~ Binomial(b + c, 0.5), the one-sided sign test for A beating K.
Python 3.10, standard library only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import winrule_table as w


def splits(a, k):
    return [(row["b"], row["c"], row["p_value"])
            for row in w.discordant_possibilities(a, k)]


class DiscordantTest(unittest.TestCase):
    def test_perfect_both(self):
        # a = k = 14: A fails nothing, so c = 0 and b = c. The only
        # split is 0/0, and with no discordant pairs p is 1 by
        # definition, since there's nothing to test.
        self.assertEqual(splits(14, 14), [(0, 0, 1.0)])

    def test_a14_k12_only_one_split(self):
        # A fails nothing, so c = 0; b - c = 2 gives b = 2.
        # P(X >= 2) for X ~ Binomial(2, 0.5) is (1/2)^2 = 0.25.
        self.assertEqual(splits(14, 12), [(2, 0, 0.25)])

    def test_a12_k10(self):
        # b - c = 2 and c <= 14 - 12 = 2, so c is 0, 1 or 2.
        # 2/0: (1/2)^2 = 0.25.
        # 3/1: P(X >= 3), X ~ Binomial(4, 0.5): (4 + 1)/16 = 0.3125.
        # 4/2: P(X >= 4), X ~ Binomial(6, 0.5):
        #      (15 + 6 + 1)/64 = 22/64 = 0.34375.
        self.assertEqual(splits(12, 10), [
            (2, 0, 0.25),
            (3, 1, 0.3125),
            (4, 2, 0.34375),
        ])

    def test_a8_k4_widest_gap(self):
        # b - c = 4 and c <= min(14 - 8, 4) = 4, so c runs 0..4.
        # 4/0: (1/2)^4 = 1/16 = 0.0625, the smallest p in the table.
        # 5/1: P(X >= 5), Binomial(6): (6 + 1)/64 = 0.109375.
        # 6/2: P(X >= 6), Binomial(8): (28 + 8 + 1)/256 = 37/256.
        # 7/3: P(X >= 7), Binomial(10):
        #      (120 + 45 + 10 + 1)/1024 = 176/1024 = 0.171875.
        # 8/4: P(X >= 8), Binomial(12):
        #      (495 + 220 + 66 + 12 + 1)/4096 = 794/4096.
        self.assertEqual(splits(8, 4), [
            (4, 0, 0.0625),
            (5, 1, 0.109375),
            (6, 2, 37 / 256),
            (7, 3, 0.171875),
            (8, 4, 794 / 4096),
        ])

    def test_a8_k8_equal_counts_many_splits(self):
        # b = c and c <= min(6, 8) = 6. Equal splits still give
        # p above 0.5, because P(X >= b) counts the middle outcome
        # itself: for 1/1 it's 3/4, for 2/2 it's (6 + 4 + 1)/16.
        self.assertEqual(splits(8, 8), [
            (0, 0, 1.0),
            (1, 1, 0.75),
            (2, 2, 11 / 16),
            (3, 3, 42 / 64),
            (4, 4, 163 / 256),
            (5, 5, 638 / 1024),
            (6, 6, 2510 / 4096),
        ])

    def test_gap_of_one_always_p_half(self):
        # With b = c + 1 the discordant total is odd and b sits
        # just past the middle, so P(X >= b) is exactly 0.5 for
        # every split. a = 10, k = 9: c <= min(4, 9) = 4.
        self.assertEqual(splits(10, 9), [
            (1, 0, 0.5),
            (2, 1, 0.5),
            (3, 2, 0.5),
            (4, 3, 0.5),
            (5, 4, 0.5),
        ])

    def test_every_split_is_consistent_with_the_counts(self):
        # Whatever the cell, a split must rebuild both pass counts:
        # both-pass = a - b = k - c, both-fail = 14 - a - c, and
        # none of those counts can be negative.
        for cell in w.winrule_table(k_tokens=15000):
            self.assertTrue(cell["discordant"], cell)
            for row in cell["discordant"]:
                self.assertEqual(row["b"] - row["c"],
                                 cell["a"] - cell["k"])
                self.assertEqual(row["discordant"], row["b"] + row["c"])
                self.assertGreaterEqual(cell["a"] - row["b"], 0)
                self.assertGreaterEqual(cell["k"] - row["c"], 0)
                self.assertGreaterEqual(14 - cell["a"] - row["c"], 0)
                self.assertGreater(row["p_value"], 0)
                self.assertLessEqual(row["p_value"], 1)

    def test_p_value_floor_is_00625(self):
        # The most lopsided split the table allows is 4/0, so no
        # cell can show p below (1/2)^4. In particular p < 0.05 is
        # unreachable on pass counts in this table.
        cells = w.winrule_table(k_tokens=15000)
        smallest = min(row["p_value"] for cell in cells
                       for row in cell["discordant"])
        self.assertEqual(smallest, 0.0625)

    def test_copied_sign_test(self):
        # The helpers copied from stats_tools.py keep its behavior:
        # 5 wins and 0 losses, one-sided, is (1/2)^5.
        result = w.sign_test(5, 0, alternative="greater")
        self.assertEqual(result["p_value"], 1 / 32)
        self.assertEqual(result["n"], 5)
        # Two-sided doubles the smaller tail: 2 * (1/32) = 1/16.
        self.assertEqual(w.sign_test(5, 0)["p_value"], 1 / 16)
        self.assertEqual(w.sign_test(0, 0)["p_value"], 1.0)


class CriteriaTest(unittest.TestCase):
    def test_pass_criterion_boundary(self):
        # k = a - 2 passes, k = a - 3 doesn't.
        self.assertTrue(w.winrule_cell(12, 10, 15000)["pass_criterion"])
        self.assertFalse(w.winrule_cell(12, 9, 15000)["pass_criterion"])
        self.assertTrue(w.winrule_cell(8, 6, 15000)["pass_criterion"])
        self.assertFalse(w.winrule_cell(8, 5, 15000)["pass_criterion"])

    def test_token_criterion_boundary(self):
        # Half of the default 39000 is 19500, and exactly half
        # counts, since the rule says at most half.
        self.assertTrue(w.winrule_cell(12, 10, 19500)["token_criterion"])
        self.assertFalse(w.winrule_cell(12, 10, 19501)["token_criterion"])
        cell = w.winrule_cell(12, 10, 19500)
        self.assertEqual(cell["a_tokens"], 39000)
        self.assertEqual(cell["token_limit"], 19500)
        # A different A mean moves the limit with it.
        self.assertTrue(
            w.winrule_cell(12, 10, 10000, a_tokens=20000)
            ["token_criterion"])
        self.assertFalse(
            w.winrule_cell(12, 10, 10001, a_tokens=20000)
            ["token_criterion"])

    def test_win_needs_both(self):
        self.assertTrue(w.winrule_cell(12, 10, 15000)["win"])
        self.assertFalse(w.winrule_cell(12, 9, 15000)["win"])
        self.assertFalse(w.winrule_cell(12, 10, 30000)["win"])
        self.assertFalse(w.winrule_cell(12, 8, 30000)["win"])

    def test_table_shape(self):
        cells = w.winrule_table(k_tokens=15000)
        # a runs 8..14 (7 values), k runs a - 4..a (5 values each).
        self.assertEqual(len(cells), 35)
        self.assertEqual(
            [(cell["a"], cell["k"]) for cell in cells],
            [(a, k) for a in range(8, 15) for k in range(a - 4, a + 1)])
        # With cheap tokens, the winning cells are exactly the
        # k >= a - 2 ones: 3 of every 5, so 21 of 35.
        self.assertEqual(sum(cell["win"] for cell in cells), 21)
        # With expensive tokens nothing wins, whatever the passes.
        cells = w.winrule_table(k_tokens=39000)
        self.assertEqual(sum(cell["win"] for cell in cells), 0)

    def test_bad_inputs_are_clear_errors(self):
        for a, k in ((15, 10), (12, 15), (-1, 0), (12, -1), (12.5, 10),
                     (True, 10)):
            with self.assertRaises(ValueError, msg=f"a={a} k={k}"):
                w.winrule_cell(a, k, 15000)
        for tokens in (0, -1, "cheap", None, float("inf")):
            with self.assertRaises(ValueError, msg=f"k_tokens={tokens}"):
                w.winrule_cell(12, 10, tokens)
            with self.assertRaises(ValueError, msg=f"a_tokens={tokens}"):
                w.winrule_cell(12, 10, 15000, a_tokens=tokens)


class SentenceTest(unittest.TestCase):
    def check_one_sentence(self, cell):
        sentence = w.win_sentence(cell)
        self.assertTrue(sentence.endswith("."), sentence)
        # One sentence means no full stop before the final one.
        # Token counts print without decimals, so this is a fair
        # check and not a formatting accident.
        self.assertNotIn(". ", sentence)
        self.assertEqual(sentence.count("."), 1, sentence)
        return sentence

    def test_win_sentence(self):
        sentence = self.check_one_sentence(w.winrule_cell(12, 10, 15000))
        self.assertIn("meets the win rule", sentence)
        self.assertIn("10 passes against A's 12", sentence)
        self.assertIn("19,500", sentence)

    def test_passes_short_sentence(self):
        sentence = self.check_one_sentence(w.winrule_cell(12, 9, 15000))
        self.assertIn("pass at least 10", sentence)

    def test_tokens_dear_sentence(self):
        sentence = self.check_one_sentence(w.winrule_cell(12, 10, 30000))
        self.assertIn("30,000", sentence)
        self.assertIn("19,500", sentence)
        self.assertIn("half of A's 39,000", sentence)

    def test_both_short_sentence(self):
        sentence = self.check_one_sentence(w.winrule_cell(12, 8, 30000))
        self.assertIn("passes at least 10", sentence)
        self.assertIn("19,500", sentence)

    def test_every_cell_has_a_sentence(self):
        for cell in w.winrule_table(k_tokens=15000):
            self.check_one_sentence(cell)
        for cell in w.winrule_table(k_tokens=30000):
            self.check_one_sentence(cell)

    def test_format_table(self):
        text = w.format_table(w.winrule_table(k_tokens=15000))
        lines = text.splitlines()
        self.assertEqual(len(lines), 36)  # header plus 35 cells
        # The a = 14, k = 10 cell has the single split 4/0 at the
        # p-value floor, and it doesn't win on passes.
        last = [line for line in lines if line.startswith("14  10")]
        self.assertEqual(len(last), 1)
        self.assertIn("4/0:0.0625", last[0])
        self.assertIn("no", last[0])

    def test_no_em_or_en_dashes_in_human_text(self):
        here = Path(__file__).resolve().parent
        for name in ("winrule_table.py", "test_winrule_table.py"):
            text = (here / name).read_text(encoding="utf-8")
            self.assertNotIn(chr(8212), text, f"em dash in {name}")
            self.assertNotIn(chr(8211), text, f"en dash in {name}")


if __name__ == "__main__":
    unittest.main()
