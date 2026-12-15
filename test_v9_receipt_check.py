"""Tests for v9_receipt_check.py v3. Run: python3 -m unittest.

The fake receipt uses the real key names (OPENED). The fake
canary scripts use the exact shapes from doc 39 (OPENED via
doc 39, not opened directly here): the model line on line 7
in the REPO, FILE = 'unsloth/<model>-GGUF',
'<model>-UD-Q4_K_M.gguf' shape, and the window as the token
-c 65536 inside a long server-launch string. The model name
below is invented. No real canary script was opened, so
extraction from one is UNTESTED.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import v9_receipt_check as tool

MODEL_LINE = ("REPO, FILE = 'unsloth/example-model-GGUF', "
              "'example-model-UD-Q4_K_M.gguf'")
LAUNCH_LINE = (
    'LAUNCH = "server --model {file} --host 127.0.0.1 '
    '--port 8080 -c 65536 --threads 4 --verbose"')


def canary(model_line=MODEL_LINE, launch_line=LAUNCH_LINE,
           extra_lines=()):
    lines = [
        "# fake canary script",
        "import os",
        "import subprocess",
        "import sys",
        "",
        "PORT = 8080",
        model_line,
        "",
        "def main():",
        "    pass",
        "",
        launch_line,
    ]
    lines.extend(extra_lines)
    return "\n".join(lines) + "\n"


CANARY = canary()


def receipt(**overrides):
    data = {
        "steps": 12,
        "passed": 3,
        "prebuilt_tag": "tag-x",
        "prebuilt_libcuda_dirs": ["/opt/cuda/lib"],
        "prebuilt_probe": "ok",
        "build_mode": "prebuilt",
        "vram_after_load": 12345,
        "preflight_tail": "ready",
        "t4k_applied": False,
        "mini_swe_agent_version": "0.0.0",
        "input_listing": ["a.py"],
        "total_min": 4.5,
        "server_log_tail": "listening",
        "f4_applied": True,
        "f4_base_sha": "aaa111",
        "f4_new_sha": "bbb222",
    }
    data.update(overrides)
    return data


class TestExactShapes(unittest.TestCase):
    def test_fixture_matches_doc39_shapes(self):
        lines = CANARY.splitlines()
        self.assertEqual(lines[6], MODEL_LINE)
        self.assertIn("-c 65536", LAUNCH_LINE)
        self.assertEqual(tool.extract_model_lines(CANARY),
                         [MODEL_LINE])
        self.assertEqual(tool.extract_window_values(CANARY),
                         [65536])

    def test_proceed(self):
        self.assertEqual(tool.check(receipt(), CANARY, CANARY), [])

    def test_receipt_without_model_or_window_keys_proceeds(self):
        data = receipt()
        self.assertNotIn("model", data)
        self.assertNotIn("window", data)
        self.assertEqual(tool.check(data, CANARY, CANARY), [])

    def test_model_line_position_does_not_matter(self):
        moved = "\n\n\n" + CANARY
        self.assertEqual(tool.check(receipt(), moved, CANARY), [])

    def test_old_word_assignment_shapes_reject(self):
        # v2 looked for MODEL and window-word assignments and
        # found none in the real scripts. A script with only
        # those shapes has no model line and no window value
        # under v3, so it rejects instead of passing.
        old = 'MODEL = "example-model"\nWINDOW = 65536\n'
        reasons = tool.check(receipt(), old, old)
        self.assertIn("v9 canary script has no model line",
                      reasons)
        self.assertIn("v9 canary script has no window value",
                      reasons)
        self.assertIn("v8 canary script has no model line",
                      reasons)
        self.assertIn("v8 canary script has no window value",
                      reasons)


class TestReceipt(unittest.TestCase):
    def test_receipt_failures_named(self):
        cases = [
            (receipt(f4_applied=False), "f4_applied is not true"),
            (receipt(f4_applied="true"), "f4_applied is not true"),
            (receipt(f4_applied=1), "f4_applied is not true"),
            (receipt(f4_new_sha="aaa111"),
             "f4_base_sha equals f4_new_sha"),
            (receipt(f4_base_sha=""), "missing"),
            (receipt(f4_new_sha="   "), "missing"),
            (receipt(f4_base_sha=123), "missing"),
            (receipt(t4k_applied=True), "t4k_applied is not false"),
            (receipt(t4k_applied=0), "t4k_applied is not false"),
            (receipt(t4k_applied="false"),
             "t4k_applied is not false"),
        ]
        for data, phrase in cases:
            reasons = tool.check(data, CANARY, CANARY)
            self.assertTrue(any(phrase in r for r in reasons),
                            (data, reasons))

    def test_missing_receipt_keys_reject(self):
        for key in ("f4_applied", "f4_base_sha", "f4_new_sha",
                    "t4k_applied"):
            data = receipt()
            del data[key]
            self.assertTrue(tool.check(data, CANARY, CANARY), key)


class TestModelLine(unittest.TestCase):
    def test_missing_model_line_names_script(self):
        no_model = canary(model_line="REPO = 'unsloth/x-GGUF'")
        reasons = tool.check(receipt(), no_model, CANARY)
        self.assertIn("v9 canary script has no model line",
                      reasons)
        reasons = tool.check(receipt(), CANARY, no_model)
        self.assertIn("v8 canary script has no model line",
                      reasons)

    def test_differing_model_rejects(self):
        other = canary(model_line=MODEL_LINE.replace(
            "example-model", "other-model"))
        reasons = tool.check(receipt(), other, CANARY)
        self.assertIn(
            "model lines differ between v9 and v8 canary scripts",
            reasons)

    def test_whole_line_compared_not_just_repo_part(self):
        # Same repo, different file part: still a different
        # whole line, so it rejects.
        other = canary(model_line=MODEL_LINE.replace(
            "UD-Q4_K_M", "UD-Q8_0"))
        reasons = tool.check(receipt(), other, CANARY)
        self.assertTrue(any("model lines differ" in r
                            for r in reasons), reasons)

    def test_quote_style_difference_rejects(self):
        other = canary(model_line=MODEL_LINE.replace("'", '"'))
        reasons = tool.check(receipt(), other, CANARY)
        self.assertTrue(any("model lines differ" in r
                            for r in reasons), reasons)

    def test_leading_indent_difference_rejects(self):
        other = canary(model_line="    " + MODEL_LINE)
        reasons = tool.check(receipt(), other, CANARY)
        self.assertTrue(any("model lines differ" in r
                            for r in reasons), reasons)

    def test_trailing_whitespace_ignored(self):
        padded = CANARY.replace("\n", "   \n")
        self.assertEqual(tool.check(receipt(), padded, CANARY),
                         [])

    def test_pattern_spacing_is_exact(self):
        # The pattern is "REPO, FILE = " with single spaces.
        # Other spacing isn't guessed at; it reads as missing
        # and rejects, which is the fail-closed direction.
        for line in (
                MODEL_LINE.replace("REPO, FILE", "REPO,FILE"),
                MODEL_LINE.replace("REPO, FILE", "REPO,  FILE"),
                MODEL_LINE.replace(" = ", "  =  "),
                MODEL_LINE.replace("REPO", "repo")):
            reasons = tool.check(
                receipt(), canary(model_line=line), CANARY)
            self.assertIn("v9 canary script has no model line",
                          reasons, line)

    def test_empty_model_value_rejects(self):
        reasons = tool.check(
            receipt(), canary(model_line="REPO, FILE = "), CANARY)
        self.assertIn("v9 canary script has no model line",
                      reasons)

    def test_multiple_model_lines_reject_even_if_identical(self):
        doubled = canary(extra_lines=[MODEL_LINE])
        reasons = tool.check(receipt(), doubled, CANARY)
        self.assertIn(
            "v9 canary script has multiple model lines", reasons)

    def test_multiple_differing_model_lines_reject(self):
        doubled = canary(extra_lines=[
            MODEL_LINE.replace("example-model", "other-model")])
        reasons = tool.check(receipt(), doubled, CANARY)
        self.assertIn(
            "v9 canary script has multiple model lines", reasons)

    def test_commented_model_line_does_not_count(self):
        commented = canary(extra_lines=["# " + MODEL_LINE])
        self.assertEqual(
            tool.check(receipt(), commented, CANARY), [])
        only_comment = canary(model_line="# " + MODEL_LINE)
        reasons = tool.check(receipt(), only_comment, CANARY)
        self.assertIn("v9 canary script has no model line",
                      reasons)


class TestWindowValue(unittest.TestCase):
    def test_missing_window_value_names_script(self):
        no_window = canary(launch_line=LAUNCH_LINE.replace(
            " -c 65536", ""))
        reasons = tool.check(receipt(), no_window, CANARY)
        self.assertIn("v9 canary script has no window value",
                      reasons)
        reasons = tool.check(receipt(), CANARY, no_window)
        self.assertIn("v8 canary script has no window value",
                      reasons)

    def test_differing_window_rejects(self):
        other = canary(launch_line=LAUNCH_LINE.replace(
            "65536", "32768"))
        reasons = tool.check(receipt(), other, CANARY)
        self.assertIn(
            "window values differ between v9 and v8 "
            "canary scripts", reasons)

    def test_window_spacing_and_leading_zero_compare_as_number(self):
        for token in ("-c    65536", "-c\t65536", "-c 065536"):
            other = canary(launch_line=LAUNCH_LINE.replace(
                "-c 65536", token))
            self.assertEqual(
                tool.check(receipt(), other, CANARY), [], token)

    def test_multiple_window_values_reject(self):
        doubled = canary(extra_lines=['OTHER = "server -c 32768"'])
        reasons = tool.check(receipt(), doubled, CANARY)
        self.assertIn(
            "v9 canary script has multiple window values",
            reasons)

    def test_multiple_same_window_values_still_reject(self):
        # Same number twice is still ambiguous: the tool can't
        # tell which token the server used, so it fails closed.
        doubled = canary(extra_lines=['OTHER = "server -c 65536"'])
        reasons = tool.check(receipt(), doubled, CANARY)
        self.assertIn(
            "v9 canary script has multiple window values",
            reasons)

    def test_longer_flags_ending_in_c_do_not_count(self):
        # None of these is a standalone -c token, so none of
        # them adds a second window value next to the real one.
        for token in ("--ctx 8192", "--c 8192", "-abc 8192",
                      "foo-c 8192", "--context-size 8192"):
            text = canary(extra_lines=[f'OTHER = "tool {token}"'])
            self.assertEqual(
                tool.check(receipt(), text, CANARY), [], token)

    def test_digits_running_into_word_or_point_do_not_count(self):
        for token in ("-c 8192x", "-c 8192.5"):
            text = canary(extra_lines=[f'OTHER = "tool {token}"'])
            self.assertEqual(
                tool.check(receipt(), text, CANARY), [], token)
            alone = canary(launch_line=LAUNCH_LINE.replace(
                "-c 65536", token))
            reasons = tool.check(receipt(), alone, CANARY)
            self.assertIn("v9 canary script has no window value",
                          reasons, token)

    def test_no_space_and_equals_spellings_reject_as_missing(self):
        for token in ("-c65536", "-c=65536"):
            alone = canary(launch_line=LAUNCH_LINE.replace(
                "-c 65536", token))
            reasons = tool.check(receipt(), alone, CANARY)
            self.assertIn("v9 canary script has no window value",
                          reasons, token)

    def test_unrelated_c_flag_beside_real_window_rejects(self):
        # A standalone -c from another tool can't be told
        # apart from the window token, so the pair reads as
        # ambiguous and rejects. That's the safe direction.
        text = canary(extra_lines=[
            'COUNT = run("grep -c 5 notes.txt")'])
        reasons = tool.check(receipt(), text, CANARY)
        self.assertIn(
            "v9 canary script has multiple window values",
            reasons)

    def test_window_token_in_comment_counts(self):
        # Comments aren't stripped, so a commented -c number
        # beside the real one is ambiguous and rejects.
        text = canary(extra_lines=["# was -c 32768 before"])
        reasons = tool.check(receipt(), text, CANARY)
        self.assertIn(
            "v9 canary script has multiple window values",
            reasons)

    def test_residual_risk_lone_unrelated_c_flag(self):
        # Known limit, flagged in the tool docstring: with no
        # real window token present, one unrelated standalone
        # -c number in each script is compared as if it were
        # the window. This test pins the behaviour so it can't
        # change silently; it isn't a claim that it's right.
        text = canary(
            launch_line='COUNT = run("grep -c 5 notes.txt")')
        self.assertEqual(tool.check(receipt(), text, text), [])


class TestCombined(unittest.TestCase):
    def test_all_failures_reported_together(self):
        other = canary(
            model_line=MODEL_LINE.replace(
                "example-model", "other-model"),
            launch_line=LAUNCH_LINE.replace("65536", "32768"))
        reasons = tool.check(
            receipt(f4_applied=False, t4k_applied=True),
            other, CANARY)
        self.assertEqual(len(reasons), 4)


class TestCli(unittest.TestCase):
    def _run_cli(self, tmp, data, v9_text, v8_text):
        receipt_path = Path(tmp) / "receipt.json"
        receipt_path.write_text(
            data if isinstance(data, str) else json.dumps(data),
            encoding="utf-8")
        paths = [str(receipt_path)]
        for name, text in (("v9.py", v9_text), ("v8.py", v8_text)):
            path = Path(tmp) / name
            path.write_text(text, encoding="utf-8")
            paths.append(str(path))
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(paths)
        return code, out.getvalue()

    def test_proceed_one_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(
                tmp, receipt(), CANARY, CANARY)
            self.assertEqual((code, text), (0, "PROCEED\n"))

    def test_reject_one_line_no_values_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = canary(model_line=MODEL_LINE.replace(
                "example-model", "marker-model"))
            code, text = self._run_cli(
                tmp, receipt(f4_new_sha="aaa111"), other, CANARY)
            self.assertEqual(code, 1)
            self.assertTrue(text.startswith("REJECT: "))
            self.assertEqual(text.count("\n"), 1)
            self.assertNotIn("marker-model", text)
            self.assertNotIn("example-model", text)
            self.assertNotIn("aaa111", text)
            self.assertNotIn("65536", text)

    def test_unreadable_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, "{broken",
                                       CANARY, CANARY)
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("REJECT: receipt"))
            self.assertEqual(text.count("\n"), 1)
            code, text = self._run_cli(tmp, "[1, 2]",
                                       CANARY, CANARY)
            self.assertEqual(code, 2)
            self.assertTrue(text.startswith("REJECT: receipt"))

    def test_unreadable_canary_scripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self._run_cli(tmp, receipt(),
                                       CANARY, CANARY)
            self.assertEqual(code, 0)
            receipt_path = str(Path(tmp) / "receipt.json")
            out = io.StringIO()
            with redirect_stdout(out):
                code = tool.main([receipt_path,
                                  "/nonexistent/v9.py",
                                  "/nonexistent/v8.py"])
            self.assertEqual(code, 2)
            self.assertIn("v9 canary script is unreadable",
                          out.getvalue())
            self.assertIn("v8 canary script is unreadable",
                          out.getvalue())
            self.assertEqual(out.getvalue().count("\n"), 1)

    def test_missing_receipt_file(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.main(["/nonexistent/receipt.json",
                              "/nonexistent/v9.py",
                              "/nonexistent/v8.py"])
        self.assertEqual(code, 2)
        self.assertIn("receipt is unreadable", out.getvalue())


if __name__ == "__main__":
    unittest.main()
