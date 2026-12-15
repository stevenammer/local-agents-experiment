#!/usr/bin/env python3
"""Tests for obs_cap_config.py. Synthetic fixtures only."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import obs_cap_config as occ

BASE = """agent:
  step_limit: 80
model:
  model_name: example
  observation_template: old
environment:
  timeout: 30
"""


class BuildCase(unittest.TestCase):
    def run_tool(self, argv, base_text=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        full = list(argv)
        if base_text is not None:
            (root / "F0.yaml").write_text(
                base_text, encoding="utf-8")
            full += ["--base", str(root / "F0.yaml")]
        out_path = root / "cap.yaml"
        full += ["--out", str(out_path)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = occ.main(full)
        written = (out_path.read_text(encoding="utf-8")
                   if out_path.exists() else None)
        return code, out.getvalue(), err.getvalue(), written


class TestGenerate(BuildCase):
    def test_template_filled_and_verified(self):
        code, _, err, written = self.run_tool(
            ["--cap", "3000", "--template",
             "head {head} tail {tail} cap {cap}"],
            base_text=BASE)
        self.assertEqual(code, 0)
        self.assertIn("model:\n  observation_template: |-",
                      written)
        self.assertIn("head 1500 tail 1500 cap 3000",
                      written)
        self.assertIn("NOT OPENED", written)
        self.assertIn("differing_top_level_keys=1", err)
        self.assertIn("base=opened", err)
        self.assertIn("added_top_key=no", err)

    def test_odd_cap_split(self):
        _, _, err, written = self.run_tool(
            ["--cap", "2001", "--template", "{head}/{tail}"])
        self.assertIn("1000/1001", written)
        self.assertIn("base=not_opened", err)
        self.assertIn("differing_top_level_keys=unknown",
                      err)

    def test_custom_key_path(self):
        code, _, _, written = self.run_tool(
            ["--cap", "2000", "--key-path",
             "model.max_observation_chars",
             "--leaf-value", "cap"],
            base_text=BASE)
        self.assertEqual(code, 0)
        self.assertIn("max_observation_chars: 2000", written)

    def test_base_without_model_key_reports_added(self):
        code, _, err, _ = self.run_tool(
            ["--cap", "3000", "--template", "x {cap}"],
            base_text="agent:\n  step_limit: 80\n")
        self.assertEqual(code, 0)
        self.assertIn("added_top_key=yes", err)
        self.assertIn("differing_top_level_keys=1", err)

    def test_placeholder_skeleton_warns(self):
        code, _, err, written = self.run_tool(
            ["--cap", "3000", "--placeholder"])
        self.assertEqual(code, 0)
        self.assertIn(occ.PLACEHOLDER, written)
        self.assertIn("not a runnable", err)

    def test_stdout_when_no_out(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = occ.main(["--cap", "3000",
                             "--template", "x {cap}"])
        self.assertEqual(code, 0)
        self.assertIn("model:", out.getvalue())
        self.assertIn("verify:", err.getvalue())


class TestFailClosed(BuildCase):
    def test_no_template_no_placeholder_refuses(self):
        code, _, err, written = self.run_tool(
            ["--cap", "3000"])
        self.assertEqual(code, 2)
        self.assertIsNone(written)
        self.assertIn("NOT OPENED", err)

    def test_bad_cap(self):
        code, _, _, written = self.run_tool(
            ["--cap", "0", "--template", "x"])
        self.assertEqual(code, 2)
        self.assertIsNone(written)

    def test_bad_key_path(self):
        for path in ("model", "model..x", "model.9x",
                     "model.x y"):
            code, _, _, _ = self.run_tool(
                ["--cap", "3000", "--key-path", path,
                 "--template", "x"])
            self.assertEqual(code, 2, path)

    def test_unknown_placeholder(self):
        code, _, _, written = self.run_tool(
            ["--cap", "3000", "--template", "{limit}"])
        self.assertEqual(code, 2)
        self.assertIsNone(written)

    def test_template_and_placeholder_conflict(self):
        code, _, _, _ = self.run_tool(
            ["--cap", "3000", "--template", "x",
             "--placeholder"])
        self.assertEqual(code, 2)

    def test_missing_base_file(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = occ.main(["--cap", "3000",
                             "--template", "x",
                             "--base", "/nonexistent.yaml"])
        self.assertEqual(code, 2)


class TestUnits(unittest.TestCase):
    def test_top_level_blocks_ignore_comments(self):
        blocks = occ.top_level_blocks(
            "# note\nmodel:\n  a: 1\n\nagent:\n  b: 2\n")
        self.assertEqual(sorted(blocks), ["agent", "model"])

    def test_differing_keys_counts_nested_change(self):
        differing = occ.differing_keys(
            BASE, BASE.replace("old", "new"))
        self.assertEqual(differing, ["model"])

    def test_verify_rejects_two_top_keys(self):
        with self.assertRaises(ValueError):
            occ.verify("model:\n  a: 1\nagent:\n  b: 2\n",
                       "model.a", None)


if __name__ == "__main__":
    unittest.main()
