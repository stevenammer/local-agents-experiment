"""Tests for config_lint.py. Run: python3 -m unittest.

The clean fixture is a minimal snippet modeled on the real
configs (mini_F0_baseline.yaml, mini_full_local.yaml, and
mini_F6_format_forgiving.yaml, all OPENED): same top-level keys,
block scalar templates, and Jinja spellings. Tests don't read
those paths, so they don't break when the files move.
"""

import unittest

import config_lint

CLEAN = """\
# UNTESTED: this config has not been run.
agent:
  system_template: |
    You are a helpful assistant that can interact with a computer.
  instance_template: |
    Please solve this issue: {{task}}

    Note: colons in template text aren't keys.
    Note: this repeated line isn't a duplicate key either.
  step_limit: 60
environment:
  timeout: 120
model:
  observation_template: |
    {%- if output.output | length < 10000 -%}
    {
      "returncode": {{ output.returncode }},
      "output": {{ output.output | tojson }}
    }
    {%- else -%}
    {
      "output_head": {{ output.output[:5000] | tojson }}
    }
    {%- endif -%}
run:
  mode: yolo
"""


class TestLint(unittest.TestCase):
    def test_clean_config_passes(self):
        self.assertEqual(config_lint.lint(CLEAN), [])

    def test_duplicate_top_level_key(self):
        problems = config_lint.lint("agent:\n  step_limit: 60\n"
                                    "agent:\n  step_limit: 30\n")
        self.assertTrue(any("duplicate key 'agent'" in p
                            for p in problems))

    def test_duplicate_nested_key(self):
        problems = config_lint.lint(
            "agent:\n  step_limit: 60\n  step_limit: 30\n")
        self.assertTrue(any("duplicate key 'step_limit'" in p
                            for p in problems))

    def test_same_key_under_different_parents_is_fine(self):
        text = ("agent:\n  timeout: 10\n"
                "environment:\n  timeout: 120\n")
        self.assertEqual(config_lint.lint(text), [])

    def test_unknown_top_level_key(self):
        problems = config_lint.lint("agent:\n  step_limit: 60\n"
                                    "telemetry:\n  on: true\n")
        self.assertTrue(any("unknown top-level key 'telemetry'" in p
                            for p in problems))

    def test_tab_is_flagged(self):
        problems = config_lint.lint("agent:\n\tstep_limit: 60\n")
        self.assertTrue(any("tab" in p for p in problems))

    def test_unclosed_jinja_variable(self):
        problems = config_lint.lint(
            "agent:\n  instance_template: |\n    fix {{task}\n")
        self.assertTrue(any("never closed" in p for p in problems))

    def test_stray_jinja_closer(self):
        problems = config_lint.lint(
            "agent:\n  instance_template: |\n    done %}\n")
        self.assertTrue(any("nothing open" in p for p in problems))

    def test_mismatched_jinja_pair(self):
        problems = config_lint.lint(
            "agent:\n  instance_template: |\n"
            "    {% if x %} {{task}} {% endif %}\n"
            "    {{ other %}\n")
        self.assertTrue(any("doesn't match" in p for p in problems))

    def test_jinja_in_comments_doesnt_count(self):
        text = "# the {{task}} variable goes here\nagent:\n" \
               "  step_limit: 60\n"
        self.assertEqual(config_lint.lint(text), [])

    def test_list_items_get_fresh_scopes(self):
        text = ("environment:\n  mounts:\n"
                "    - name: a\n      path: /a\n"
                "    - name: b\n      path: /b\n")
        self.assertEqual(config_lint.lint(text), [])

    def test_main_exit_codes(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.yaml"
            good.write_text(CLEAN, encoding="utf-8")
            self.assertEqual(config_lint.main([str(good)]), 0)
            bad = Path(tmp) / "bad.yaml"
            bad.write_text("nope:\n  x: 1\n", encoding="utf-8")
            self.assertEqual(config_lint.main([str(bad)]), 1)
            self.assertEqual(
                config_lint.main([str(Path(tmp) / "gone.yaml")]), 2)


if __name__ == "__main__":
    unittest.main()
