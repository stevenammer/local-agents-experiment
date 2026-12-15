"""Tests for v9_receipt_check.py. Run: python3 -m unittest.

The fake receipt uses the real key names (OPENED). The fake
canary scripts aren't real scripts; those are NOT OPENED,
so the extraction is UNTESTED against them.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import v9_receipt_check as tool

CANARY = (
    'MODEL = "model-x"\n'
    "WINDOW = 32768\n"
    "print(MODEL, WINDOW)\n"
)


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


class TestCheck(unittest.TestCase):
    def test_proceed(self):
        self.assertEqual(tool.check(receipt(), CANARY, CANARY), [])

    def test_receipt_without_model_or_window_keys_proceeds(self):
        # Regression test: v1 rejected real receipts because
        # it looked for model and window keys that aren't
        # there. This receipt hasn't got either key.
        data = receipt()
        self.assertNotIn("model", data)
        self.assertNotIn("window", data)
        self.assertEqual(tool.check(data, CANARY, CANARY), [])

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

    def test_missing_model_line_names_script(self):
        no_model = "WINDOW = 32768\n"
        reasons = tool.check(receipt(), no_model, CANARY)
        self.assertIn(
            "v9 canary script has no model setting line", reasons)
        reasons = tool.check(receipt(), CANARY, no_model)
        self.assertIn(
            "v8 canary script has no model setting line", reasons)

    def test_missing_window_line_names_script(self):
        no_window = 'MODEL = "model-x"\n'
        reasons = tool.check(receipt(), no_window, CANARY)
        self.assertIn(
            "v9 canary script has no window setting line", reasons)
        reasons = tool.check(receipt(), CANARY, no_window)
        self.assertIn(
            "v8 canary script has no window setting line", reasons)

    def test_differing_model_rejects(self):
        other = CANARY.replace("model-x", "model-y")
        reasons = tool.check(receipt(), other, CANARY)
        self.assertTrue(any("model setting lines differ" in r
                            for r in reasons), reasons)

    def test_differing_window_rejects(self):
        other = CANARY.replace("32768", "16384")
        reasons = tool.check(receipt(), other, CANARY)
        self.assertTrue(any("window setting lines differ" in r
                            for r in reasons), reasons)

    def test_window_spellings(self):
        for line in ("WINDOW = 32768", "window = 32768",
                     "CTX = 32768", "context = 32768",
                     "MAX_MODEL_LEN = 32768",
                     "context_window = 32768"):
            text = 'MODEL = "model-x"\n' + line + "\n"
            self.assertEqual(tool.check(receipt(), text, text),
                             [], line)
            other = text.replace("32768", "16384")
            self.assertTrue(tool.check(receipt(), other, text),
                            line)

    def test_model_name_token_and_case(self):
        text = 'MODEL_NAME = "model-x"\nWINDOW = 32768\n'
        self.assertEqual(tool.check(receipt(), text, text), [])
        lower = 'model = "model-x"\nWINDOW = 32768\n'
        reasons = tool.check(receipt(), lower, lower)
        self.assertTrue(any("no model setting line" in r
                            for r in reasons), reasons)

    def test_trailing_whitespace_ignored_inner_is_not(self):
        padded = CANARY.replace("\n", "   \n")
        self.assertEqual(tool.check(receipt(), padded, CANARY),
                         [])
        spaced = CANARY.replace("MODEL = ", "MODEL  =  ")
        self.assertTrue(tool.check(receipt(), spaced, CANARY))

    def test_order_and_repeats_do_not_matter(self):
        flipped = ("WINDOW = 32768\n"
                   'MODEL = "model-x"\n'
                   'MODEL = "model-x"\n')
        self.assertEqual(tool.check(receipt(), flipped, CANARY),
                         [])

    def test_usage_and_comparison_lines_do_not_count(self):
        text = ('if MODEL == "model-y":\n'
                "    raise SystemExit(WINDOW)\n")
        reasons = tool.check(receipt(), text, CANARY)
        self.assertTrue(any("no model setting line" in r
                            for r in reasons), reasons)
        self.assertTrue(any("no window setting line" in r
                            for r in reasons), reasons)

    def test_all_failures_reported_together(self):
        reasons = tool.check(
            receipt(f4_applied=False, t4k_applied=True),
            'MODEL = "model-y"\nWINDOW = 1\n', CANARY)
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
            other = CANARY.replace("model-x", "secret-model-name")
            code, text = self._run_cli(
                tmp, receipt(f4_new_sha="aaa111"), other, CANARY)
            self.assertEqual(code, 1)
            self.assertTrue(text.startswith("REJECT: "))
            self.assertEqual(text.count("\n"), 1)
            self.assertNotIn("secret-model-name", text)
            self.assertNotIn("model-x", text)
            self.assertNotIn("aaa111", text)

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
