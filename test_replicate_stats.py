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


if __name__ == "__main__":
    unittest.main()
