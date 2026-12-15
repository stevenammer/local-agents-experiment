"""Tests for run_variance_report.py. Run: python3 -m unittest."""

import unittest

import run_variance_report as tool


def groups_of(*specs):
    return [(name, [tool.parse_vector(v) for v in vectors])
            for name, vectors in specs]


class TestParsing(unittest.TestCase):
    def test_vector_with_commas_and_spaces(self):
        self.assertEqual(tool.parse_vector("1, 0,0 1"),
                         [1, 0, 0, 1])

    def test_bad_vectors_raise(self):
        for bad in ("", "102", "pass", "  "):
            with self.assertRaises(ValueError, msg=bad):
                tool.parse_vector(bad)

    def test_bare_vectors_form_one_group(self):
        groups = tool.parse_groups(["10", "00"], [])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0][1], [[1, 0], [0, 0]])

    def test_named_groups(self):
        groups = tool.parse_groups(
            [], ["first=10,00", "second=11,11"])
        self.assertEqual([name for name, _v in groups],
                         ["first", "second"])

    def test_no_vectors_raises(self):
        with self.assertRaises(ValueError):
            tool.parse_groups([], [])

    def test_mismatched_lengths_raise(self):
        with self.assertRaises(ValueError):
            tool.parse_groups(["100", "10"], [])
        with self.assertRaises(ValueError):
            tool.parse_groups([], ["a=100,100", "b=10,10"])

    def test_bad_group_shape_raises(self):
        for bad in ("novectors", "=10,00", "name="):
            with self.assertRaises(ValueError, msg=bad):
                tool.parse_groups([], [bad])


class TestFlips(unittest.TestCase):
    def test_doc36_example_counts(self):
        groups = groups_of(("v5/v8", ["100001", "000001"]),
                           ("v6/v7", ["100001", "100001"]))
        per_task, flips, pairs = tool.flip_counts(groups)
        self.assertEqual(per_task, [1, 0, 0, 0, 0, 0])
        self.assertEqual(flips, 1)
        self.assertEqual(pairs, 12)

    def test_three_repeats_count_consecutive_boundaries(self):
        groups = groups_of(("g", ["10", "00", "10"]))
        per_task, flips, pairs = tool.flip_counts(groups)
        self.assertEqual(per_task, [2, 0])
        self.assertEqual((flips, pairs), (2, 4))

    def test_single_run_group_flagged_and_skipped(self):
        groups = groups_of(("pair", ["10", "00"]),
                           ("solo", ["11"]))
        report = tool.summarize(groups, sims=100)
        self.assertEqual(report["single_run_groups"], ["solo"])
        self.assertEqual(report["task_pairs"], 2)
        self.assertIn("single run", tool.format_report(report))

    def test_no_repeat_pairs_is_error_not_zero(self):
        groups = groups_of(("a", ["10"]), ("b", ["00"]))
        with self.assertRaises(ValueError):
            tool.summarize(groups, sims=100)

    def test_interval_for_one_of_twelve_is_wide(self):
        low, high = tool.clopper_pearson(1, 12)
        self.assertLess(low, 1 / 12)
        self.assertGreater(high, 0.35)


class TestSimulation(unittest.TestCase):
    def test_seeded_simulation_is_reproducible(self):
        groups = groups_of(("g", ["100001", "000001"]))
        first = tool.summarize(groups, sims=500, seed=7)
        second = tool.summarize(groups, sims=500, seed=7)
        self.assertEqual(first["simulation"]["histogram"],
                         second["simulation"]["histogram"])

    def test_zero_flip_rate_is_degenerate_and_flagged(self):
        groups = groups_of(("g", ["100001", "100001"]))
        report = tool.summarize(groups, sims=200)
        self.assertEqual(report["flip_rate"], 0.0)
        self.assertEqual(report["simulation"]["histogram"],
                         {"2": 200})
        self.assertEqual(
            report["simulation"]["prob_total_moves"], 0.0)
        self.assertIn("degenerate", tool.format_report(report))

    def test_all_flip_rate_inverts_totals(self):
        groups = groups_of(("g", ["100000", "011111"]))
        report = tool.summarize(groups, sims=100)
        self.assertEqual(report["flip_rate"], 1.0)
        self.assertEqual(
            set(report["simulation"]["histogram"]), {"1", "5"})

    def test_example_report_shape(self):
        groups = [(name, [tool.parse_vector(v) for v in vectors])
                  for name, vectors in tool.EXAMPLE_GROUPS]
        report = tool.summarize(groups, sims=2000, seed=0)
        self.assertAlmostEqual(report["flip_rate"], 1 / 12)
        self.assertEqual(report["per_task_flips"]["T1"], 1)
        self.assertEqual(report["simulation"]["n"], 6)
        self.assertEqual(report["simulation"]["baselines"],
                         [2, 1, 2, 2])
        text = tool.format_report(report)
        self.assertIn("model of wobble, not a measurement", text)
        self.assertIn("signals, not evidence", text)

    def test_scaled_n_is_labeled(self):
        groups = groups_of(("g", ["100001", "000001"]))
        report = tool.summarize(groups, sims=100, n=12)
        self.assertTrue(
            report["simulation"]["baselines_scaled"])
        self.assertEqual(report["simulation"]["baselines"],
                         [4, 2])
        self.assertIn("scaled", tool.format_report(report))

    def test_bad_simulation_inputs_raise(self):
        groups = groups_of(("g", ["10", "00"]))
        with self.assertRaises(ValueError):
            tool.summarize(groups, sims=0)
        with self.assertRaises(ValueError):
            tool.summarize(groups, sims=10, n=0)

    def test_histogram_counts_every_sim(self):
        groups = groups_of(("g", ["101", "001", "111"]))
        report = tool.summarize(groups, sims=333)
        self.assertEqual(
            sum(report["simulation"]["histogram"].values()), 333)


class TestMain(unittest.TestCase):
    def test_main_example_and_vectors(self):
        self.assertEqual(tool.main(["--example",
                                    "--sims", "100"]), 0)
        self.assertEqual(
            tool.main(["--vector", "100001",
                       "--vector", "000001",
                       "--sims", "100", "--json"]), 0)
        self.assertEqual(
            tool.main(["--group", "a=10,00",
                       "--group", "b=11,11",
                       "--sims", "100"]), 0)

    def test_main_bad_input_exits_2(self):
        self.assertEqual(tool.main([]), 2)
        self.assertEqual(tool.main(["--vector", "10"]), 2)
        self.assertEqual(
            tool.main(["--example", "--vector", "10"]), 2)
        self.assertEqual(
            tool.main(["--vector", "10", "--vector", "00",
                       "--sims", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
