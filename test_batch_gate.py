#!/usr/bin/env python3
"""Offline tests for batch_gate.py."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

import batch_gate

CONFIG = {
    "forbidden_path_patterns": ["**/hidden_tests/**", "*vault*"],
    "sealed_task_ids": ["sealed-task-alpha"],
    "sealed_id_patterns": ["sealed-[0-9]+"],
    "forbidden_content_patterns": ["hidden test answers"],
    "secret_patterns": ["AKIA[0-9A-Z]{16}",
                        "-----BEGIN [A-Z ]*PRIVATE KEY"],
}


def make_folder(tmp, files):
    root = Path(tmp) / "kernel"
    root.mkdir()
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return root


def check(root, config=None):
    return batch_gate.check_folder(
        root, batch_gate.load_config(config or CONFIG))


class CheckTests(unittest.TestCase):
    def test_clean_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run_batch.py": "print('hello')\n",
                "kernel-metadata.json": '{"id": "u/k"}\n',
                "data/input.txt": "screening task text\n",
            })
            self.assertEqual(check(root), [])

    def test_hidden_test_path_and_vault_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run.py": "x = 1\n",
                "hidden_tests/test_x.py": "assert True\n",
                "sub/vault_notes.txt": "notes\n",
            })
            findings = check(root)
            self.assertTrue(any("forbidden_path" in f
                                and "hidden_tests" in f
                                for f in findings))
            self.assertTrue(any("forbidden_path" in f
                                and "vault_notes" in f
                                for f in findings))

    def test_sealed_id_in_content_and_path_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run.py": "tasks = ['sealed-task-alpha']\n",
                "sealed-task-alpha.txt": "x\n",
            })
            findings = check(root)
            self.assertTrue(any(f.startswith("sealed_task_id:")
                                for f in findings))
            self.assertTrue(any("sealed_task_id_in_path" in f
                                for f in findings))
            # The gate output itself must not leak the sealed id.
            for finding in findings:
                self.assertNotIn("sealed-task-alpha", finding)

    def test_sealed_pattern_and_forbidden_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run.py": "# see sealed-42\n"
                          "# Hidden Test Answers below\n",
            })
            findings = check(root)
            self.assertTrue(any("sealed_id_pattern" in f
                                for f in findings))
            self.assertTrue(any("forbidden_content" in f
                                for f in findings))

    def test_secret_found_but_never_echoed(self):
        secret = "AKIA" + "A" * 16
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run.py": f"key = '{secret}'\n",
                "key.pem": "-----BEGIN RSA PRIVATE KEY-----\n",
            })
            findings = check(root)
            secrets = [f for f in findings if f.startswith("secret:")]
            self.assertEqual(len(secrets), 2)
            for finding in findings:
                self.assertNotIn(secret, finding)
                self.assertNotIn("PRIVATE KEY", finding)

    def test_git_history_reported_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "run.py": "x = 1\n",
                ".git/config": "[core]\n",
                ".git/objects/ab/cdef": "blob\n",
                "sub/.git/HEAD": "ref: refs/heads/main\n",
            })
            findings = check(root)
            git = [f for f in findings if f.startswith("git_history")]
            self.assertEqual(len(git), 2)

    def test_symlink_is_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x = 1\n"})
            outside = Path(tmp) / "outside.txt"
            outside.write_text("sealed-task-alpha\n",
                               encoding="utf-8")
            os.symlink(outside, root / "link.txt")
            findings = check(root)
            self.assertTrue(any(f.startswith("symlink:")
                                for f in findings))

    def test_large_file_is_unscanned_finding_not_skip(self):
        config = dict(CONFIG, max_file_bytes=10)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x = 1\n" * 10})
            findings = check(root, config)
            self.assertTrue(any("unscanned_large_file" in f
                                for f in findings))

    def test_binary_file_still_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {
                "blob.bin": b"\x00\xff sealed-task-alpha \x00",
            })
            findings = check(root)
            self.assertTrue(any(f.startswith("sealed_task_id:")
                                for f in findings))

    def test_empty_folder_is_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {})
            findings = check(root)
            self.assertTrue(any("empty_folder" in f
                                for f in findings))

    def test_patterns_are_config_driven(self):
        # Same folder, different config, different verdict: the
        # patterns are not hardcoded in the tool.
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "token = 'abc123'\n"})
            self.assertEqual(check(root), [])
            strict = {"secret_patterns": ["abc123"]}
            self.assertTrue(check(root, strict))


class ConfigTests(unittest.TestCase):
    def test_empty_config_rejected(self):
        with self.assertRaises(ValueError):
            batch_gate.load_config({})
        with self.assertRaises(ValueError):
            batch_gate.load_config({"secret_patterns": []})

    def test_unknown_key_and_bad_regex_rejected(self):
        with self.assertRaises(ValueError):
            batch_gate.load_config({"secrets": ["x"]})
        with self.assertRaises(ValueError):
            batch_gate.load_config({"secret_patterns": ["[unclosed"]})


class MainTests(unittest.TestCase):
    def run_main(self, root, config):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "gate.json"
            config_path.write_text(json.dumps(config),
                                   encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = batch_gate.main(
                    [str(root), "--config", str(config_path)])
            return code, out.getvalue(), err.getvalue()

    def test_clean_exit_0_findings_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x = 1\n"})
            code, out, _ = self.run_main(root, CONFIG)
            self.assertEqual(code, 0)
            self.assertIn("clean", out)
            (root / "run.py").write_text(
                "x = 'sealed-task-alpha'\n", encoding="utf-8")
            code, out, _ = self.run_main(root, CONFIG)
            self.assertEqual(code, 1)
            self.assertIn("do not upload", out)
            self.assertNotIn("sealed-task-alpha", out)

    def test_bad_config_exit_2_not_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x = 1\n"})
            code, out, err = self.run_main(root, {})
            self.assertEqual(code, 2)
            self.assertNotIn("clean", out)
            self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
