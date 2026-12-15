#!/usr/bin/env python3
"""Tests for stats_tools.py. Run: python3 -m unittest test_stats_tools -v

Expected values are hand-computed; the arithmetic is in the comments
next to each assertion. Python 3.10, standard library only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats_tools as st

HERE = Path(__file__).resolve().parent


class McNemarTest(unittest.TestCase):
    def test_nine_one_split(self):
        # b=9, c=1, so 10 discordant pairs. Under the null each pair
        # is a fair coin: P(X >= 9) = (C(10,9) + C(10,10)) / 2^10
        # = (10 + 1) / 1024 = 0.0107421875. Two-sided doubles it:
        # 22 / 1024 = 0.021484375.
        result = st.mcnemar_exact(9, 1)
        self.assertEqual(result["discordant"], 10)
        self.assertAlmostEqual(result["p_value"], 22 / 1024, places=12)
        self.assertAlmostEqual(
            st.mcnemar_exact(9, 1, "greater")["p_value"], 11 / 1024,
            places=12)
        # P(X <= 9) = 1 - P(X = 10) = 1 - 1/1024 = 1023/1024.
        self.assertAlmostEqual(
            st.mcnemar_exact(9, 1, "less")["p_value"], 1023 / 1024,
            places=12)
        # Swapping b and c mirrors the one-sided values.
        self.assertAlmostEqual(
            st.mcnemar_exact(1, 9, "less")["p_value"], 11 / 1024,
            places=12)
        self.assertAlmostEqual(st.mcnemar_exact(1, 9)["p_value"],
                               22 / 1024, places=12)

    def test_small_splits_cannot_reach_005(self):
        # 5-0: two-sided p = 2 / 2^5 = 2/32 = 0.0625, above 0.05.
        # That is why N = 5 paired tasks can never reject two-sided.
        self.assertAlmostEqual(st.mcnemar_exact(5, 0)["p_value"],
                               0.0625, places=12)
        # 7-1: P(X >= 7) = (C(8,7) + C(8,8)) / 256 = 9/256, doubled
        # is 18/256 = 0.0703125. Only 8-0 rejects at N = 8:
        # 2/256 = 0.0078125.
        self.assertAlmostEqual(st.mcnemar_exact(7, 1)["p_value"],
                               18 / 256, places=12)
        self.assertAlmostEqual(st.mcnemar_exact(8, 0)["p_value"],
                               2 / 256, places=12)
        # 12-2 at N = 14: P(X >= 12) = (C(14,12) + C(14,13) +
        # C(14,14)) / 2^14 = (91 + 14 + 1) / 16384 = 106/16384,
        # doubled 212/16384 = 0.012939453125. 11-3 adds C(14,11)=364,
        # giving 2 * 470 / 16384 = 0.057373046875, above 0.05.
        self.assertAlmostEqual(st.mcnemar_exact(12, 2)["p_value"],
                               212 / 16384, places=12)
        self.assertAlmostEqual(st.mcnemar_exact(11, 3)["p_value"],
                               940 / 16384, places=12)

    def test_no_discordant_pairs(self):
        self.assertEqual(st.mcnemar_exact(0, 0)["p_value"], 1.0)
        self.assertEqual(st.mcnemar_exact(3, 3)["p_value"], 1.0)

    def test_sign_test_agrees(self):
        # Same exact binomial null, so the same counts give the
        # same p-values as McNemar above.
        self.assertAlmostEqual(st.sign_test(9, 1)["p_value"],
                               22 / 1024, places=12)
        self.assertAlmostEqual(st.sign_test(9, 1, "greater")["p_value"],
                               11 / 1024, places=12)
        self.assertEqual(st.sign_test(0, 0)["p_value"], 1.0)

    def test_bad_inputs(self):
        for call in (lambda: st.mcnemar_exact(-1, 2),
                     lambda: st.mcnemar_exact(1.5, 2),
                     lambda: st.mcnemar_exact(1, 2, "sideways"),
                     lambda: st.sign_test(True, 2)):
            with self.assertRaises(ValueError):
                call()


class ClopperPearsonTest(unittest.TestCase):
    def test_zero_of_ten(self):
        # Upper bound solves (1 - p)^10 = 0.025, so p = 1 - 0.025^0.1
        # = 1 - 0.69150289 = 0.30849711. Lower is 0 by definition.
        result = st.clopper_pearson(0, 10)
        self.assertEqual(result["lower"], 0.0)
        self.assertAlmostEqual(result["upper"], 1 - 0.025 ** 0.1,
                               places=9)

    def test_ten_of_ten(self):
        # Mirror image: lower solves p^10 = 0.025, p = 0.69150289.
        result = st.clopper_pearson(10, 10)
        self.assertAlmostEqual(result["lower"], 0.025 ** 0.1, places=9)
        self.assertEqual(result["upper"], 1.0)

    def test_five_of_ten(self):
        # Standard table value for 5/10 at 95 percent:
        # 0.18709 to 0.81291, symmetric around 0.5.
        result = st.clopper_pearson(5, 10)
        self.assertAlmostEqual(result["lower"], 0.187086, places=5)
        self.assertAlmostEqual(result["upper"], 0.812914, places=5)
        self.assertAlmostEqual(result["lower"] + result["upper"], 1.0,
                               places=9)

    def test_interval_widens_with_confidence(self):
        narrow = st.clopper_pearson(5, 10, confidence=0.90)
        wide = st.clopper_pearson(5, 10, confidence=0.99)
        self.assertLess(wide["lower"], narrow["lower"])
        self.assertGreater(wide["upper"], narrow["upper"])

    def test_bad_inputs(self):
        for call in (lambda: st.clopper_pearson(11, 10),
                     lambda: st.clopper_pearson(0, 0),
                     lambda: st.clopper_pearson(1, 10, confidence=1.0)):
            with self.assertRaises(ValueError):
                call()


class BootstrapTest(unittest.TestCase):
    def test_constant_difference(self):
        # Every resample mean is 2, so the interval collapses to 2.
        result = st.paired_bootstrap_ci([2, 2, 2], seed=1, resamples=200)
        self.assertEqual(result["estimate"], 2.0)
        self.assertEqual(result["lower"], 2.0)
        self.assertEqual(result["upper"], 2.0)

    def test_seed_reproduces(self):
        first = st.paired_bootstrap_ci([0, 10, 4, -3], seed=42,
                                       resamples=500)
        second = st.paired_bootstrap_ci([0, 10, 4, -3], seed=42,
                                        resamples=500)
        self.assertEqual(first, second)
        self.assertAlmostEqual(first["estimate"], 11 / 4, places=12)
        self.assertLessEqual(first["lower"], first["estimate"])
        self.assertGreaterEqual(first["upper"], first["estimate"])

    def test_ratio_constant(self):
        # A: (100 + 200) tokens / (1 + 2) accepted = 100 per change.
        # B: (50 + 100) / (1 + 2) = 50. Difference 50, and each task
        # alone also gives 100 vs 50, so every resample gives 50.
        result = st.paired_bootstrap_ratio_ci(
            [(100, 1, 50, 1), (200, 2, 100, 2)], seed=7, resamples=200)
        self.assertEqual(result["estimate"], 50.0)
        self.assertEqual(result["lower"], 50.0)
        self.assertEqual(result["upper"], 50.0)
        self.assertEqual(result["skipped_resamples"], 0)

    def test_ratio_estimate_and_skips(self):
        # A: 300 tokens / 1 accepted = 300. B: 300 / 3 = 100.
        # Difference 200. Resamples drawing only task 2 give A zero
        # accepted, so some resamples must be skipped and counted.
        pairs = [(100, 1, 100, 1), (200, 0, 200, 2)]
        result = st.paired_bootstrap_ratio_ci(pairs, seed=3,
                                              resamples=500)
        self.assertEqual(result["estimate"], 200.0)
        self.assertGreater(result["skipped_resamples"], 0)
        again = st.paired_bootstrap_ratio_ci(pairs, seed=3, resamples=500)
        self.assertEqual(result, again)

    def test_bad_inputs(self):
        for call in (
                lambda: st.paired_bootstrap_ci([], seed=1),
                lambda: st.paired_bootstrap_ci([1], seed=1, resamples=0),
                lambda: st.paired_bootstrap_ratio_ci([], seed=1),
                lambda: st.paired_bootstrap_ratio_ci([(1, 2, 3)], seed=1),
                # Agent A accepted nothing overall: ratio undefined.
                lambda: st.paired_bootstrap_ratio_ci(
                    [(100, 0, 50, 1)], seed=1)):
            with self.assertRaises(ValueError):
                call()


class DetectableDifferenceTest(unittest.TestCase):
    def test_table_at_80_percent_power(self):
        rows = st.smallest_detectable_difference_table()
        self.assertEqual([row["n"] for row in rows], [5, 8, 14])
        by_n = {row["n"]: row for row in rows}
        # N = 5: even a 5-0 split has two-sided p = 0.0625, so no
        # difference is detectable at alpha 0.05. None, not a guess.
        self.assertIsNone(by_n[5]["mcnemar_detectable_difference"])
        # N = 8: only 8-0 rejects (see McNemar tests), so power is
        # q^8 + (1 - q)^8. Setting q^8 = 0.80 gives q = 0.97249 and
        # a difference of 2q - 1 = 0.94498. The 0.001 grid in q
        # lands on 0.946.
        self.assertAlmostEqual(by_n[8]["mcnemar_detectable_difference"],
                               0.946, places=3)
        # N = 14: rejection needs 12-2 or better. Exact enumeration
        # reaches 80 percent power at q = 0.889, difference 0.778.
        self.assertAlmostEqual(by_n[14]["mcnemar_detectable_difference"],
                               0.778, places=3)
        # Normal-approx dz: (1.959964 + 0.841621) / sqrt(n)
        # = 2.801585 / sqrt(n). n=5: 1.2529, n=8: 0.9905,
        # n=14: 0.7488.
        self.assertAlmostEqual(by_n[5]["paired_mean_dz_normal_approx"],
                               1.2529, places=3)
        self.assertAlmostEqual(by_n[8]["paired_mean_dz_normal_approx"],
                               0.9905, places=3)
        self.assertAlmostEqual(by_n[14]["paired_mean_dz_normal_approx"],
                               0.7488, places=3)

    def test_lower_discordant_rate_is_harder(self):
        # At discordant rate 0.5 and N = 14, even q = 1 gives power
        # P(M >= 6) for M ~ Binomial(14, 0.5), because a unanimous
        # split only rejects with at least 6 discordant pairs
        # (2 / 2^6 = 0.03125, but 2 / 2^5 = 0.0625). That tail is
        # about 0.788, below 0.80, so nothing is detectable.
        self.assertIsNone(st.smallest_detectable_difference(
            14, discordant_rate=0.5))
        # More tasks help: at N = 14 with every pair discordant the
        # detectable difference beats N = 8.
        self.assertLess(st.smallest_detectable_difference(14),
                        st.smallest_detectable_difference(8))

    def test_bad_inputs(self):
        for call in (lambda: st.smallest_detectable_difference(0),
                     lambda: st.smallest_detectable_difference(
                         8, discordant_rate=0),
                     lambda: st.smallest_detectable_difference(
                         8, power=1.0)):
            with self.assertRaises(ValueError):
                call()


class HygieneTest(unittest.TestCase):
    def test_no_em_or_en_dashes(self):
        for name in ("stats_tools.py", "test_stats_tools.py"):
            text = (HERE / name).read_text(encoding="utf-8")
            self.assertNotIn(chr(8212), text, f"em dash in {name}")
            self.assertNotIn(chr(8211), text, f"en dash in {name}")


if __name__ == "__main__":
    unittest.main()
