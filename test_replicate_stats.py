"""Tests for replicate_stats.py. Run: python3 -m unittest."""

import unittest

import replicate_stats as rs


class TestClopperPearson(unittest.TestCase):
    def test_zero_of_six(self):
        low, high = rs.clopper_pearson(0, 6)
        self.assertEqual(low, 0.0)
        # Known value: 1 - 0.025 ** (1/6) = 0.4593.
        self.assertAlmostEqual(high, 0.4593, places=3)

    def test_six_of_six(self):
        low, high = rs.clopper_pearson(6, 6)
        self.assertAlmostEqual(low, 0.5407, places=3)
        self.assertEqual(high, 1.0)

    def test_three_of_six(self):
        low, high = rs.clopper_pearson(3, 6)
        self.assertAlmostEqual(low, 0.118, places=2)
        self.assertAlmostEqual(high, 0.882, places=2)

    def test_symmetry(self):
        low, high = rs.clopper_pearson(2, 6)
        mirror_low, mirror_high = rs.clopper_pearson(4, 6)
        self.assertAlmostEqual(low, 1 - mirror_high, places=6)
        self.assertAlmostEqual(high, 1 - mirror_low, places=6)

    def test_interval_contains_rate_and_widens_when_small(self):
        low, high = rs.clopper_pearson(7, 24)
        self.assertLess(low, 7 / 24)
        self.assertGreater(high, 7 / 24)
        small_low, small_high = rs.clopper_pearson(1, 3)
        self.assertGreater(small_high - small_low, high - low)

    def test_bad_inputs_raise(self):
        with self.assertRaises(ValueError):
            rs.clopper_pearson(0, 0)
        with self.assertRaises(ValueError):
            rs.clopper_pearson(7, 6)
        with self.assertRaises(ValueError):
            rs.clopper_pearson(-1, 6)


class TestSummarize(unittest.TestCase):
    def test_example_from_the_queue(self):
        text = rs.summarize([1, 1, 3, 2], 6)
        self.assertIn("Screening only: signals, not evidence.", text)
        self.assertIn("mean vault pass per run: 1.75 of 6", text)
        self.assertIn("range across runs: 1 to 3", text)
        self.assertIn("pooled: 7/24", text)
        self.assertIn("Clopper-Pearson", text)

    def test_single_run(self):
        text = rs.summarize([3], 6)
        self.assertIn("range across runs: 3 to 3", text)

    def test_zero_runs_is_honest_error(self):
        with self.assertRaises(ValueError):
            rs.summarize([], 6)

    def test_zero_denominator_is_honest_error(self):
        with self.assertRaises(ValueError):
            rs.summarize([0], 0)

    def test_count_above_denominator(self):
        with self.assertRaises(ValueError):
            rs.summarize([7], 6)

    def test_negative_count(self):
        with self.assertRaises(ValueError):
            rs.summarize([-1], 6)


class TestCli(unittest.TestCase):
    def test_comma_and_space_forms(self):
        self.assertEqual(rs.parse_counts(["1,1,3,2"]), [1, 1, 3, 2])
        self.assertEqual(rs.parse_counts(["1", "1", "3", "2"]),
                         [1, 1, 3, 2])

    def test_main_exit_codes(self):
        self.assertEqual(rs.main(["1,1,3,2", "--out-of", "6"]), 0)
        self.assertEqual(rs.main([]), 2)
        self.assertEqual(rs.main(["1", "--out-of", "0"]), 2)
        self.assertEqual(rs.main(["nope"]), 2)



class TestQueue12Crosschecks(unittest.TestCase):
    """Edge cases from the queue 12 review (job 22)."""

    def test_doc36_shape_two_repeats_each(self):
        # Sanitized shape only: counts 2, 1, 2, 2 out of 6.
        text = rs.summarize([2, 1, 2, 2], 6)
        self.assertIn("runs: 4", text)
        self.assertIn("mean vault pass per run: 1.75 of 6", text)
        self.assertIn("range across runs: 1 to 2", text)
        self.assertIn("pooled: 7/24", text)

    def test_bool_count_is_not_one(self):
        with self.assertRaises(ValueError):
            rs.summarize([True], 6)
        with self.assertRaises(ValueError):
            rs.summarize([1], True)

    def test_float_count_is_value_error_not_type_error(self):
        with self.assertRaises(ValueError):
            rs.summarize([1.5], 6)
        with self.assertRaises(ValueError):
            rs.summarize([2.0], 6)
        with self.assertRaises(ValueError):
            rs.summarize([1], 6.0)

    def test_text_and_none_counts(self):
        for bad in ("12", None, 3, [None], ["1"]):
            with self.assertRaises(ValueError):
                rs.summarize(bad, 6)

    def test_generator_counts_work(self):
        text = rs.summarize(iter([1, 2]), 6)
        self.assertIn("runs: 2", text)

    def test_alpha_outside_open_interval(self):
        for bad in (0, 1, -0.5, 2, float("nan"), float("inf"),
                    True, "0.05"):
            with self.assertRaises(ValueError):
                rs.clopper_pearson(3, 6, alpha=bad)

    def test_clopper_pearson_bad_types(self):
        for k, n in ((1.5, 6), (True, 6), (3, 6.0), ("3", 6)):
            with self.assertRaises(ValueError):
                rs.clopper_pearson(k, n)

    def test_large_pooled_count_does_not_overflow(self):
        # The math.comb form raised OverflowError here.
        low, high = rs.clopper_pearson(5000, 10000)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertAlmostEqual(low, 0.4902, places=3)
        self.assertAlmostEqual(high, 0.5098, places=3)

    def test_parse_counts_rejects_int_quirks(self):
        for bad in (["1_0"], ["+1"], ["1.0"], ["1e1"], [""],
                    ["1,,2"], [","], ["1;2"], [1], "1,2"):
            with self.assertRaises(ValueError):
                rs.parse_counts(bad)

    def test_parse_counts_still_takes_spaces_and_minus(self):
        self.assertEqual(rs.parse_counts([" 1 , 2 ", "-1"]),
                         [1, 2, -1])
        self.assertEqual(rs.parse_counts([]), [])

    def test_cli_bad_count_forms_exit_2(self):
        self.assertEqual(rs.main(["1_0"]), 2)
        self.assertEqual(rs.main(["1,,2"]), 2)
        self.assertEqual(rs.main(["-1"]), 2)
        self.assertEqual(rs.main(["7"]), 2)

    def test_all_zero_and_all_pass(self):
        self.assertIn("pooled: 0/12", rs.summarize([0, 0], 6))
        self.assertIn("pooled: 12/12", rs.summarize([6, 6], 6))

if __name__ == "__main__":
    unittest.main()
