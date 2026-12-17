"""Tests for model_io. All notes and outputs here are made up."""

import unittest

import model_io


class ParseLabelTest(unittest.TestCase):
    def test_bucket_plain(self):
        self.assertEqual(model_io.parse_answer("bucket", "errand"), "errand")

    def test_bucket_caps_and_period(self):
        self.assertEqual(model_io.parse_answer("bucket", "Task."), "task")

    def test_bucket_extra_words(self):
        raw = "I would say this one is an appointment, definitely."
        self.assertEqual(model_io.parse_answer("bucket", raw), "appointment")

    def test_bucket_first_label_wins(self):
        raw = "idea, though it could become a task later"
        self.assertEqual(model_io.parse_answer("bucket", raw), "idea")

    def test_bucket_no_label_is_none(self):
        self.assertIsNone(model_io.parse_answer("bucket", "not sure at all"))

    def test_notify_caps_period_extra_words(self):
        raw = "Level: NOW. It cannot wait."
        self.assertEqual(model_io.parse_answer("notify", raw), "now")

    def test_notify_batch(self):
        self.assertEqual(
            model_io.parse_answer("notify", "batch it for later"), "batch")

    def test_notify_ignore(self):
        self.assertEqual(model_io.parse_answer("notify", "Ignore"), "ignore")

    def test_notify_no_label_is_none(self):
        self.assertIsNone(model_io.parse_answer("notify", "maybe tomorrow"))


class ParseDueTest(unittest.TestCase):
    def test_due_plain_json(self):
        raw = '{"task": "water the plants", "due": "2026-12-20"}'
        self.assertEqual(model_io.parse_answer("due", raw),
                         {"task": "water the plants", "due": "2026-12-20"})

    def test_due_code_fence(self):
        raw = '```json\n{"task": "call the vet", "due": "2026-12-19"}\n```'
        self.assertEqual(model_io.parse_answer("due", raw),
                         {"task": "call the vet", "due": "2026-12-19"})

    def test_due_words_around_json(self):
        raw = 'Sure! {"task": "fix the gate", "due": "2026-12-22"} Hope that helps.'
        self.assertEqual(model_io.parse_answer("due", raw)["due"],
                         "2026-12-22")

    def test_due_none_word(self):
        raw = '{"task": "learn the piano", "due": "none"}'
        self.assertEqual(model_io.parse_answer("due", raw),
                         {"task": "learn the piano", "due": None})

    def test_due_empty_string(self):
        raw = '{"task": "sort the garage", "due": ""}'
        self.assertIsNone(model_io.parse_answer("due", raw)["due"])

    def test_due_null(self):
        raw = '{"task": "read that book", "due": null}'
        self.assertIsNone(model_io.parse_answer("due", raw)["due"])

    def test_due_bad_date_becomes_none(self):
        raw = '{"task": "paint the fence", "due": "2026-13-40"}'
        self.assertEqual(model_io.parse_answer("due", raw),
                         {"task": "paint the fence", "due": None})

    def test_due_bare_date(self):
        self.assertEqual(model_io.parse_answer("due", "due 2026-12-25"),
                         {"task": "", "due": "2026-12-25"})

    def test_due_nothing_usable_is_none(self):
        self.assertIsNone(model_io.parse_answer("due", "no idea, sorry"))


class ParseSummaryTest(unittest.TestCase):
    def test_summary_plain(self):
        raw = "Pick up the parcel from the front desk on Friday."
        self.assertEqual(model_io.parse_answer("summary", raw), raw)

    def test_summary_two_lines_joined(self):
        raw = "Team lunch moved to noon.\nBring the printed list."
        self.assertEqual(model_io.parse_answer("summary", raw),
                         "Team lunch moved to noon. Bring the printed list.")

    def test_summary_over_140_cut_at_word(self):
        raw = " ".join(["word"] * 60)
        got = model_io.parse_answer("summary", raw)
        self.assertLess(len(got), 140)
        self.assertTrue(got.endswith("word"))
        self.assertNotIn("\n", got)

    def test_summary_code_fence(self):
        raw = "```\nThe gate code changes next week.\n```"
        self.assertEqual(model_io.parse_answer("summary", raw),
                         "The gate code changes next week.")

    def test_summary_empty_is_none(self):
        self.assertIsNone(model_io.parse_answer("summary", "  \n  "))


class ParseEdgeTest(unittest.TestCase):
    def test_empty_raw_is_none_every_job(self):
        for job in model_io.JOBS:
            self.assertIsNone(model_io.parse_answer(job, ""))

    def test_non_string_raw_is_none(self):
        self.assertIsNone(model_io.parse_answer("bucket", None))

    def test_unknown_job_raises(self):
        with self.assertRaises(ValueError):
            model_io.parse_answer("mood", "task")
        with self.assertRaises(ValueError):
            model_io.build_prompt("mood", "a note")


class BuildPromptTest(unittest.TestCase):
    def test_bucket_prompt_names_every_label(self):
        prompt = model_io.build_prompt("bucket", "a made up note")
        for label in model_io.BUCKET_LABELS:
            self.assertIn(label, prompt)

    def test_notify_prompt_names_every_label(self):
        prompt = model_io.build_prompt("notify", "a made up note")
        for label in model_io.NOTIFY_LABELS:
            self.assertIn(label, prompt)

    def test_due_prompt_names_shape(self):
        prompt = model_io.build_prompt("due", "a made up note")
        for piece in ("task", "due", "YYYY-MM-DD", "null", "2026-12-17"):
            self.assertIn(piece, prompt)

    def test_summary_prompt_names_limit(self):
        prompt = model_io.build_prompt("summary", "a made up note")
        self.assertIn("140", prompt)
        self.assertIn("one line", prompt)

    def test_prompts_under_120_words_and_carry_note(self):
        for job in model_io.JOBS:
            prompt = model_io.build_prompt(job, "a short made up note")
            self.assertLess(len(prompt.split()), 120)
            self.assertIn("a short made up note", prompt)


if __name__ == "__main__":
    unittest.main()
