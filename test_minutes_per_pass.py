"""Tests for minutes_per_pass.py. Run: python3 -m unittest.

The worked-example numbers (v5 43 min 2/6, v8 51 1/6,
v6 90 2/6, v7 75 2/6) come from the queue 12 table
(OPENED: doc 36). n=6 is screening throughout.
"""

import contextlib
import io
import unittest

import minutes_per_pass as tool


def run_main(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = tool.main(argv)
    return code, out.getvalue()


class ParseTests(unittest.TestCase):
    def test_full_spec(self):
        self.assertEqual(tool.parse_spec("v5:43:2/6"),
                         ("v5", 43.0, 2, 6))

    def test_spec_without_total(self):
        self.assertEqual(tool.parse_spec("v5:43.5:2"),
                         ("v5", 43.5, 2, None))

    def test_zero_passes_parses(self):
        self.assertEqual(tool.parse_spec("v9:30:0/6"),
                         ("v9", 30.0, 0, 6))

    def test_bad_specs_raise(self):
        for spec in ("v5:43", "v5", ":43:2/6", "v5:soon:2/6",
                     "v5:-1:2/6", "v5:43:two/6", "v5:43:7/6",
                     "v5:43:2/0", "v5:43:-1/6", "v5:43:2/6/6"):
            with self.assertRaises(ValueError, msg=spec):
                tool.parse_spec(spec)


class FigureTests(unittest.TestCase):
    def test_worked_example_figures(self):
        self.assertEqual(tool.minutes_per_pass(43, 2), 21.5)
        self.assertEqual(tool.minutes_per_pass(51, 1), 51.0)
        self.assertEqual(tool.minutes_per_pass(90, 2), 45.0)
        self.assertEqual(tool.minutes_per_pass(75, 2), 37.5)

    def test_zero_passes_is_undefined(self):
        self.assertIsNone(tool.minutes_per_pass(30, 0))
        table = tool.format_table([("v9", 30.0, 0, 6)])
        self.assertIn("undefined min per vault pass", table)

    def test_note_line_always_present(self):
        for runs in ([("v5", 43.0, 2, 6)],
                     [("v5", 43.0, 2, 6), ("v8", 51.0, 1, 6)]):
            self.assertIn("swing hard", tool.format_table(runs))

    def test_pooled_line_only_for_multiple_runs(self):
        one = tool.format_table([("v5", 43.0, 2, 6)])
        self.assertNotIn("pooled:", one)
        two = tool.format_table([("v5", 43.0, 2, 6),
                                 ("v8", 51.0, 1, 6)])
        self.assertIn("pooled: 94 min, 3 vault pass, 31.3", two)

    def test_pooled_zero_passes_undefined(self):
        table = tool.format_table([("v9", 30.0, 0, 6),
                                   ("v10", 40.0, 0, 6)])
        self.assertIn("pooled: 70 min, 0 vault pass, undefined",
                      table)


class MainTests(unittest.TestCase):
    def test_example(self):
        code, out = run_main(["--example"])
        self.assertEqual(code, 0)
        for fragment in ("v5: 43 min, 2/6 vault pass, 21.5",
                         "v8: 51 min, 1/6 vault pass, 51.0",
                         "v6: 90 min, 2/6 vault pass, 45.0",
                         "v7: 75 min, 2/6 vault pass, 37.5",
                         "swing hard"):
            self.assertIn(fragment, out)

    def test_runs_from_argv(self):
        code, out = run_main(["v5:43:2/6", "v8:51:1/6"])
        self.assertEqual(code, 0)
        self.assertIn("21.5 min per vault pass", out)

    def test_no_runs_exit_2(self):
        code, _ = run_main([])
        self.assertEqual(code, 2)

    def test_bad_spec_exit_2(self):
        code, _ = run_main(["v5:43:9/6"])
        self.assertEqual(code, 2)

    def test_example_with_runs_exit_2(self):
        code, _ = run_main(["--example", "v5:43:2/6"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
