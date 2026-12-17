"""Tests for nb_regress.py, using tiny fake notebooks built here."""

import contextlib
import io
import json
import os
import tempfile
import unittest

import nb_regress


def notebook(*cells):
    """Build a fake notebook dict from (cell_type, source) pairs."""
    return {
        "cells": [
            {"cell_type": cell_type, "source": source} for cell_type, source in cells
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def code(source):
    return ("code", source)


def markdown(source):
    return ("markdown", source)


class NbRegressTest(unittest.TestCase):
    def run_guard(self, older, newer, checks, extra_args=()):
        """Write the three inputs to a temp dir and run main() on them."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for filename, data in (
                ("older.ipynb", older),
                ("newer.ipynb", newer),
                ("checks.json", checks),
            ):
                path = os.path.join(tmp, filename)
                with open(path, "w", encoding="utf-8") as handle:
                    if isinstance(data, str):
                        handle.write(data)
                    else:
                        json.dump(data, handle)
                paths.append(path)
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = nb_regress.main([*extra_args, *paths])
            return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_kept_check_passes(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("setup()\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT A", "PASS"])

    def test_lost_check_fails(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("setup()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 1)
        self.assertEqual(out.splitlines(), ["LOST A", "FAIL"])

    def test_already_missing_is_missing_in_both_and_fails(self):
        older = notebook(code("setup()\n"))
        newer = notebook(code("setup()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 1)
        self.assertEqual(out.splitlines(), ["MISSING-IN-BOTH A", "FAIL"])

    def test_regex_check(self):
        older = notebook(code("kill_server()\n"))
        newer = notebook(code("kill_the_server()\n"))
        checks = [{"name": "B", "regex": r"kill.*server\(\)"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT B", "PASS"])

    def test_markdown_mention_does_not_count(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(markdown("remember to call keep_me()\n"), code("setup()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 1)
        self.assertEqual(out.splitlines(), ["LOST A", "FAIL"])

    def test_source_as_list_of_lines_vs_one_string(self):
        older = notebook(code(["PIN = 'v3'\n", "keep_me()\n"]))
        newer = notebook(code("PIN = 'v3'\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT A", "PASS"])

    def test_changed_pin_reported_but_does_not_fail(self):
        older = notebook(code("PIN = 'v3'\nREPO = \"alpha\"\nkeep_me()\n"))
        newer = notebook(code("PIN = 'v5'\nREPO = \"alpha\"\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(
            out.splitlines(),
            ["KEPT A", "PIN CHANGED PIN: 'v3' -> 'v5'", "PASS"],
        )

    def test_pin_present_in_only_one_notebook(self):
        # A kept check rides along, since an empty checks list won't run.
        older = notebook(code("OLD_ONLY = 'x'\nkeep_me()\n"))
        newer = notebook(code("NEW_ONLY = 'y'\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "KEPT A",
                "PIN CHANGED OLD_ONLY: 'x' -> (absent)",
                "PIN CHANGED NEW_ONLY: (absent) -> 'y'",
                "PASS",
            ],
        )

    def test_lowercase_assignment_is_not_a_pin(self):
        older = notebook(code("pin = 'v3'\nkeep_me()\n"))
        newer = notebook(code("pin = 'v5'\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT A", "PASS"])

    def test_checks_wrapper_object(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("keep_me()\n"))
        checks = {"checks": [{"name": "A", "literal": "keep_me()"}]}
        exit_code, out, _ = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT A", "PASS"])

    def test_empty_checks_list_exits_2(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("keep_me()\n"))
        for checks in ([], {"checks": []}):
            with self.subTest(checks=checks):
                exit_code, out, err = self.run_guard(older, newer, checks)
                self.assertEqual(exit_code, 2)
                self.assertEqual(out, "")
                self.assertIn("doesn't declare any checks", err)

    def test_strict_pins_changed_pin_fails(self):
        older = notebook(code("PIN = 'v3'\nkeep_me()\n"))
        newer = notebook(code("PIN = 'v5'\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(
            older, newer, checks, extra_args=["--strict-pins"]
        )
        self.assertEqual(exit_code, 1)
        self.assertEqual(
            out.splitlines(),
            ["KEPT A", "PIN CHANGED PIN: 'v3' -> 'v5'", "FAIL"],
        )

    def test_strict_pins_unchanged_pin_passes(self):
        older = notebook(code("PIN = 'v3'\nkeep_me()\n"))
        newer = notebook(code("PIN = 'v3'\nkeep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(
            older, newer, checks, extra_args=["--strict-pins"]
        )
        self.assertEqual(exit_code, 0)
        self.assertEqual(out.splitlines(), ["KEPT A", "PASS"])

    def test_strict_pins_pin_in_only_one_notebook_fails(self):
        older = notebook(code("PIN = 'v3'\nkeep_me()\n"))
        newer = notebook(code("keep_me()\n"))
        checks = [{"name": "A", "literal": "keep_me()"}]
        exit_code, out, _ = self.run_guard(
            older, newer, checks, extra_args=["--strict-pins"]
        )
        self.assertEqual(exit_code, 1)
        self.assertEqual(
            out.splitlines(),
            ["KEPT A", "PIN CHANGED PIN: 'v3' -> (absent)", "FAIL"],
        )

    def test_bad_regex_exits_2(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("keep_me()\n"))
        checks = [{"name": "A", "regex": "keep_me("}]
        exit_code, out, err = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 2)
        self.assertEqual(out, "")
        self.assertIn("bad regex", err)

    def test_malformed_check_exits_2(self):
        older = notebook(code("keep_me()\n"))
        newer = notebook(code("keep_me()\n"))
        checks = [{"name": "A", "literal": "x", "regex": "y"}]
        exit_code, _, err = self.run_guard(older, newer, checks)
        self.assertEqual(exit_code, 2)
        self.assertIn("exactly one", err)

    def test_invalid_notebook_json_exits_2(self):
        newer = notebook(code("keep_me()\n"))
        exit_code, _, err = self.run_guard("{not json", newer, [])
        self.assertEqual(exit_code, 2)
        self.assertIn("isn't valid JSON", err)

    def test_missing_file_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "nope.ipynb")
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = nb_regress.main([missing, missing, missing])
            self.assertEqual(exit_code, 2)
            self.assertIn("can't read", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
