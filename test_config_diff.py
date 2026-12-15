"""Tests for config_diff.py.

Every test runs the tool as a subprocess against real files in a
temporary directory, because the exit code is half of the contract and
it isn't visible if we only call the functions directly.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "config_diff.py"

BASE = """\
agent:
  step_limit: 60
model:
  name: example-model
environment:
  timeout: 120
"""


def run_tool(first_text: str, second_text: str, *extra_args: str) -> subprocess.CompletedProcess:
    """Write two configs to a temp folder and run the tool on them."""
    with tempfile.TemporaryDirectory() as folder:
        first = Path(folder) / "first.yaml"
        second = Path(folder) / "second.yaml"
        first.write_text(first_text, encoding="utf-8")
        second.write_text(second_text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), *extra_args, str(first), str(second)],
            capture_output=True,
            text=True,
            check=False,
        )


class ConfigDiffTests(unittest.TestCase):
    """Exit codes, key counting and diff output."""

    def test_identical_files_pass(self) -> None:
        result = run_tool(BASE, BASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("No differing top-level keys.", result.stdout)

    def test_one_key_differs_passes_by_default(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        result = run_tool(BASE, changed)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): agent", result.stdout)

    def test_two_keys_differ_fails_with_exit_1(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        changed = changed.replace("timeout: 120", "timeout: 60")
        result = run_tool(BASE, changed)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (2): agent, environment", result.stdout)
        self.assertIn("FAIL:", result.stdout)

    def test_max_keys_2_allows_two_keys(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        changed = changed.replace("timeout: 120", "timeout: 60")
        result = run_tool(BASE, changed, "--max-keys", "2")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK:", result.stdout)

    def test_max_keys_0_rejects_one_key(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        result = run_tool(BASE, changed, "--max-keys", "0")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_added_key_counts(self) -> None:
        changed = BASE + "extra:\n  enabled: true\n"
        result = run_tool(BASE, changed)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): extra", result.stdout)

    def test_removed_key_counts(self) -> None:
        changed = BASE.replace("environment:\n  timeout: 120\n", "")
        result = run_tool(BASE, changed)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): environment", result.stdout)

    def test_added_key_plus_changed_key_fails(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        changed += "extra:\n  enabled: true\n"
        result = run_tool(BASE, changed)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (2): agent, extra", result.stdout)

    def test_nested_only_change_counts_as_its_top_level_key(self) -> None:
        first = "model:\n  kwargs:\n    temperature: 0.0\n"
        second = "model:\n  kwargs:\n    temperature: 0.7\n"
        result = run_tool(first, second)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): model", result.stdout)

    def test_comment_only_change_does_not_count(self) -> None:
        first = "# the control arm\n" + BASE
        second = "# a different note\n" + BASE.replace(
            "model:\n", "model:\n  # pick the model here\n"
        )
        result = run_tool(first, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("No differing top-level keys.", result.stdout)
        # The comments don't count, but they still show in the diff.
        self.assertIn("-# the control arm", result.stdout)
        self.assertIn("+# a different note", result.stdout)

    def test_blank_line_change_does_not_count(self) -> None:
        second = BASE.replace("model:\n", "\n\nmodel:\n")
        result = run_tool(BASE, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("No differing top-level keys.", result.stdout)

    def test_commented_out_key_is_not_a_key(self) -> None:
        second = BASE + "# agent:\n#   step_limit: 1\n"
        result = run_tool(BASE, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("No differing top-level keys.", result.stdout)

    def test_inline_comment_change_counts(self) -> None:
        # The value line itself changed, so it counts even though the
        # value didn't. That's the documented conservative rule.
        first = "environment:\n  timeout: 120  # seconds\n"
        second = "environment:\n  timeout: 120  # two minutes\n"
        result = run_tool(first, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): environment", result.stdout)

    def test_column_zero_list_items_belong_to_the_key_above(self) -> None:
        first = "tags:\n- alpha\n- beta\n"
        second = "tags:\n- alpha\n- gamma\n"
        result = run_tool(first, second)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): tags", result.stdout)

    def test_key_reorder_does_not_count(self) -> None:
        second = """\
model:
  name: example-model
agent:
  step_limit: 60
environment:
  timeout: 120
"""
        result = run_tool(BASE, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("No differing top-level keys.", result.stdout)

    def test_quoted_key_is_recognised(self) -> None:
        first = '"my key":\n  value: 1\n'
        second = '"my key":\n  value: 2\n'
        result = run_tool(first, second)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): my key", result.stdout)

    def test_preamble_change_counts(self) -> None:
        # Meaningful lines before the first key can't sneak past.
        first = "- alpha\nagent:\n  step_limit: 60\n"
        second = "- beta\nagent:\n  step_limit: 60\n"
        result = run_tool(first, second, "--max-keys", "0")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Differing top-level keys (1): <preamble>", result.stdout)

    def test_diff_output_contains_changed_lines(self) -> None:
        changed = BASE.replace("step_limit: 60", "step_limit: 30")
        result = run_tool(BASE, changed)
        self.assertIn("-  step_limit: 60", result.stdout)
        self.assertIn("+  step_limit: 30", result.stdout)

    def test_missing_file_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            existing = Path(folder) / "exists.yaml"
            existing.write_text(BASE, encoding="utf-8")
            missing = Path(folder) / "missing.yaml"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(missing), str(existing)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("can't read", result.stderr)

    def test_missing_second_file_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            existing = Path(folder) / "exists.yaml"
            existing.write_text(BASE, encoding="utf-8")
            missing = Path(folder) / "missing.yaml"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(existing), str(missing)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("can't read", result.stderr)

    def test_no_arguments_exits_2(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_negative_max_keys_exits_2(self) -> None:
        result = run_tool(BASE, BASE, "--max-keys", "-1")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_help_exits_0_and_documents_the_flag(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("--max-keys", result.stdout)
        self.assertIn("Exit codes", result.stdout)


if __name__ == "__main__":
    unittest.main()
