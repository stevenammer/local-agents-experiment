#!/usr/bin/env python3
"""Tests for report_fill.py, on fake CSVs only.

Run with: python3 -m unittest test_report_fill -v
"""

import os
import unittest

import report_fill


def make_csv(a_passes, k_passes, tasks=14, a_tokens=39000,
             k_tokens=10000, arm_a="A", arm_k="K", drop=(),
             blank_tokens=(), blank_pass=()):
    """CSV where the first a_passes tasks pass for A, likewise K."""
    lines = ["task,arm,vault_pass,tokens"]
    for index in range(1, tasks + 1):
        task = f"t{index}"
        for arm, passes, tokens in (
                (arm_a, a_passes, a_tokens),
                (arm_k, k_passes, k_tokens)):
            if (task, arm) in drop:
                continue
            passed = "" if (task, arm) in blank_pass else (
                "pass" if index <= passes else "fail")
            token_text = "" if (task, arm) in blank_tokens else tokens
            lines.append(f"{task},{arm},{passed},{token_text}")
    return "\n".join(lines) + "\n"


MINIMAL_TEMPLATE = "\n".join([
    "| Preregistration hash | TBD |",
    "| Arm A definition | TBD |",
    "| Arm K definition | TBD |",
    "| A | TBD of 14 | TBD | TBD | TBD | 1.00 |",
    "| K | TBD of 14 | TBD | TBD | TBD | TBD |",
    "- Pass criterion: TBD. Criterion met, yes or no: TBD.",
    "- Token criterion: TBD. Criterion met, yes or no: TBD.",
] + ["| TBD | TBD | TBD | TBD | TBD | TBD |"] * 14 + [
    "| Both arms pass | TBD |",
    "| Arm A passes, arm K fails | TBD |",
    "| Arm K passes, arm A fails | TBD |",
    "| Both arms fail | TBD |",
    "| Not scored in one or both arms | TBD |",
    "| Total | TBD, and it must equal 14 |",
    "Check: the counts above add up to 14, yes or no: TBD.",
    "- Pairs where arm K passes and arm A fails, called b: TBD.",
    "- Pairs where arm A passes and arm K fails, called c: TBD.",
    "- Discordant pairs, n = b + c: TBD.",
    "- Concordant pairs: TBD.",
    "- Exact one-sided sign-test p-value, in arm K's favour: TBD.",
    "- How it was computed, script name and version: TBD.",
    "That's a floor, not a result. TBD",
    "| Fewer than 14 tasks have a scored pass or fail in both arms | TBD |",
    "| Either arm has zero accepted changes, so tokens per accepted change or the ratio vs A is undefined | TBD |",
    "| Token counts are missing, incomplete, or weren't counted the same way in both arms | TBD |",
    "If any row above is yes, the verdict is can't tell, TBD",
    "Row that applies: TBD. Numbers that put it in that row: TBD.",
    "Chosen paragraph, copied from above with numbers filled in: TBD.",
]) + "\n"


class AnalyzeTest(unittest.TestCase):
    def analyze(self, text, **kwargs):
        rows = report_fill.parse_csv(
            text, kwargs.pop("arm_a", "A"), kwargs.pop("arm_k", "K"))
        return report_fill.analyze(rows, **kwargs)

    def test_win(self):
        stats = self.analyze(make_csv(10, 9))
        self.assertEqual(stats["verdict"], "Win")
        self.assertEqual(stats["reasons"], [])
        self.assertTrue(stats["pass_criterion"])
        self.assertTrue(stats["token_criterion"])
        self.assertEqual(stats["paired"]["paired"], 14)
        self.assertEqual(stats["a_tokens_per_accepted"], 14 * 39000 / 10)
        self.assertEqual(stats["k_tokens_per_accepted"], 14 * 10000 / 9)
        self.assertIsNotNone(stats["cell"])

    def test_no_win_on_passes(self):
        stats = self.analyze(make_csv(12, 9))
        self.assertEqual(stats["verdict"], "No win")
        self.assertFalse(stats["pass_criterion"])
        self.assertTrue(stats["token_criterion"])

    def test_no_win_on_tokens(self):
        stats = self.analyze(make_csv(10, 10, k_tokens=39000))
        self.assertEqual(stats["verdict"], "No win")
        self.assertTrue(stats["pass_criterion"])
        self.assertFalse(stats["token_criterion"])

    def test_cant_tell_when_a_task_is_missing(self):
        stats = self.analyze(make_csv(10, 9, drop={("t14", "K")}))
        self.assertEqual(stats["verdict"], "Can't tell")
        self.assertEqual(stats["paired"]["paired"], 13)
        self.assertTrue(any("13 of 14" in r for r in stats["reasons"]))

    def test_cant_tell_on_blank_pass_and_blank_tokens(self):
        stats = self.analyze(make_csv(
            10, 9, blank_pass={("t3", "A")},
            blank_tokens={("t4", "K")}))
        self.assertEqual(stats["verdict"], "Can't tell")
        self.assertTrue(any("token counts are missing" in r
                            for r in stats["reasons"]))

    def test_cant_tell_on_zero_passes(self):
        stats = self.analyze(make_csv(10, 0))
        self.assertEqual(stats["verdict"], "Can't tell")
        self.assertIsNone(stats["k_tokens_per_accepted"])
        self.assertIsNone(stats["ratio"])
        self.assertIsNone(stats["token_criterion"])

    def test_discordant_orientation_follows_template(self):
        # A passes t1..t10, K passes t1..t9 plus nothing else, so
        # the only discordant pair is A only: template b=0, c=1.
        stats = self.analyze(make_csv(10, 9))
        self.assertEqual((stats["b"], stats["c"]), (0, 1))
        self.assertEqual(stats["discordant"], 1)
        # One-sided in K's favour with b=0 of n=1 is p = 1.
        self.assertEqual(stats["p_value"], 1.0)

    def test_custom_arm_names(self):
        text = make_csv(10, 9, arm_a="frontier", arm_k="local")
        rows = report_fill.parse_csv(text, "frontier", "local")
        stats = report_fill.analyze(rows, "frontier", "local")
        self.assertEqual(stats["verdict"], "Win")

    def test_parse_errors(self):
        with self.assertRaises(ValueError):
            report_fill.parse_csv("task,arm,vault_pass\nt1,A,pass\n")
        with self.assertRaises(ValueError):
            report_fill.parse_csv(make_csv(1, 1, tasks=1)
                                  + "t1,A,pass,5\n")
        with self.assertRaises(ValueError):
            report_fill.parse_csv(
                "task,arm,vault_pass,tokens\nt1,Z,pass,5\n")
        with self.assertRaises(ValueError):
            report_fill.parse_csv(
                "task,arm,vault_pass,tokens\nt1,A,maybe,5\n")
        with self.assertRaises(ValueError):
            report_fill.parse_csv(
                "task,arm,vault_pass,tokens\nt1,A,pass,-5\n")


class FillTest(unittest.TestCase):
    def fill(self, text, **kwargs):
        rows = report_fill.parse_csv(text)
        stats = report_fill.analyze(rows, **kwargs)
        return report_fill.fill_report(MINIMAL_TEMPLATE, stats)

    def test_win_fill(self):
        filled = self.fill(make_csv(10, 9))
        self.assertIn("| A | 10 of 14 | 10 | 546,000 | 54,600 | 1.00 |",
                      filled)
        self.assertIn("| t1 | TBD | pass | pass | 39,000 | 10,000 |",
                      filled)
        self.assertIn("| t14 | TBD | fail | fail | 39,000 | 10,000 |",
                      filled)
        self.assertIn("| Both arms pass | 9 |", filled)
        self.assertIn("| Arm A passes, arm K fails | 1 |", filled)
        self.assertIn("called b: 0.", filled)
        self.assertIn("called c: 1.", filled)
        self.assertIn("Row that applies: 2 (Win).", filled)
        self.assertIn("that's a win", filled)
        # Fields a CSV cannot answer stay TBD.
        self.assertIn("| Preregistration hash | TBD |", filled)
        self.assertIn("still TBD and must be checked", filled)

    def test_cant_tell_fill(self):
        filled = self.fill(make_csv(10, 9, drop={("t14", "K")}))
        self.assertIn("Row that applies: 1 (Can't tell).", filled)
        self.assertIn("We can't tell from this run", filled)
        self.assertIn("| Not scored in one or both arms | 1 |", filled)
        self.assertIn("| Total | 14, and it must equal 14 |", filled)
        self.assertIn("both arms | yes |", filled)

    def test_no_win_fill_names_failed_criterion(self):
        filled = self.fill(make_csv(12, 9))
        self.assertIn("Row that applies: 3 (No win).", filled)
        self.assertIn("the criterion that failed was "
                      "the pass criterion", filled)

    def test_template_without_anchors_is_an_error(self):
        rows = report_fill.parse_csv(make_csv(10, 9))
        stats = report_fill.analyze(rows)
        with self.assertRaises(ValueError):
            report_fill.fill_report("# empty template\n", stats)

    @unittest.skipUnless(
        os.path.isfile(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "night-queue2", "out",
            "REPORT_TEMPLATE.md")),
        "real REPORT_TEMPLATE.md not in this workspace layout")
    def test_fill_real_template(self):
        path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "night-queue2", "out", "REPORT_TEMPLATE.md")
        with open(path, encoding="utf-8") as handle:
            template = handle.read()
        rows = report_fill.parse_csv(make_csv(10, 9))
        stats = report_fill.analyze(rows)
        filled = report_fill.fill_report(template, stats)
        self.assertIn("| A | 10 of 14 |", filled)
        self.assertIn("Row that applies: 2 (Win).", filled)
        self.assertIn("| t14 | TBD | fail | fail |", filled)
        # Sealed-record fields are not invented.
        self.assertIn("| Preregistration hash | TBD |", filled)


if __name__ == "__main__":
    unittest.main()
