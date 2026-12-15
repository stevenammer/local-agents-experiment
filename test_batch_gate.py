#!/usr/bin/env python3
"""Offline tests for batch_gate.py."""

import base64
import codecs
import contextlib
import gzip
import io
import json
import os
import tarfile
import tempfile
import unittest
import zipfile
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


class AdversarialTests(unittest.TestCase):
    """Cases the queue 8 gate passed clean. All values invented."""

    def findings_for(self, files, config=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, files)
            return check(root, config)

    def assert_flagged(self, files, prefix, config=None):
        findings = self.findings_for(files, config)
        self.assertTrue(
            any(f.startswith(prefix) for f in findings),
            f"expected {prefix} in {findings}")
        return findings

    def test_case_variant_sealed_id(self):
        self.assert_flagged(
            {"run.py": "SEALED-TASK-ALPHA\n"}, "sealed_task_id:")
        findings = self.assert_flagged(
            {"SEALED-TASK-ALPHA.txt": "x\n"},
            "sealed_task_id_in_path:")
        for finding in findings:
            self.assertNotIn("SEALED-TASK-ALPHA", finding)

    def test_patterns_apply_to_filenames(self):
        secret = "AKIA" + "A" * 16
        findings = self.assert_flagged(
            {secret + ".txt": "x\n"}, "secret_in_path:")
        for finding in findings:
            self.assertNotIn(secret, finding)
        self.assert_flagged({"sealed-42.txt": "x\n"},
                            "sealed_id_pattern_in_path:")
        self.assert_flagged({"hidden test answers.txt": "x\n"},
                            "forbidden_content_in_path:")

    def test_forbidden_glob_ignores_case_and_lookalikes(self):
        self.assert_flagged({"Hidden_Tests/t.py": "x\n"},
                            "forbidden_path:")
        self.assert_flagged({"VAULT_notes.txt": "x\n"},
                            "forbidden_path:")
        # Cyrillic small letter es standing in for s.
        self.assert_flagged({"hidden_te\u0455ts/t.py": "x\n"},
                            "forbidden_path:")

    def test_split_across_lines_and_concatenation(self):
        self.assert_flagged(
            {"run.py": "AKIA\n" + "A" * 16 + "\n"}, "secret:")
        self.assert_flagged(
            {"run.py": "key = 'AKIA' + '" + "A" * 16 + "'\n"},
            "secret:")
        self.assert_flagged(
            {"run.py": "sealed-\ntask-alpha\n"}, "sealed_task_id:")

    def test_escape_layers(self):
        cases = [
            r'{"t": "sealed\u002dtask\u002dalpha"}',
            "sealed%2Dtask%2Dalpha",
            "sealed%252Dtask%252Dalpha",
            "sealed&#45;task-alpha",
            r"sealed\x2dtask\x2dalpha",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assert_flagged({"d.txt": text + "\n"},
                                    "sealed_task_id:")

    def test_encoded_blobs(self):
        encoded = base64.b64encode(
            b"sealed-task-alpha").decode()
        self.assert_flagged({"run.py": encoded + "\n"},
                            "sealed_task_id:")
        double = base64.b64encode(encoded.encode()).decode()
        self.assert_flagged({"run.py": double + "\n"},
                            "sealed_task_id:")
        self.assert_flagged(
            {"run.py": b"sealed-task-alpha".hex() + "\n"},
            "sealed_task_id:")
        secret_b64 = base64.b64encode(
            ("AKIA" + "A" * 16).encode()).decode()
        self.assert_flagged({"run.py": secret_b64 + "\n"},
                            "secret:")
        self.assert_flagged(
            {"run.py": "ahpla-ksat-delaes\n"}, "sealed_task_id:")
        rot13 = codecs.encode("sealed-task-alpha", "rot_13")
        self.assert_flagged({"run.py": rot13 + "\n"},
                            "sealed_task_id:")

    def test_unicode_disguises(self):
        cases = [
            "ｓｅａｌｅｄ-task-alpha",
            "sealed\u200b-task-alpha",
            "se\u0430led-task-alpha",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assert_flagged({"run.py": text + "\n"},
                                    "sealed_task_id:")
        self.assert_flagged(
            {"d.txt": "sealed-task-alpha".encode("utf-16-le")},
            "sealed_task_id:")

    def test_builtin_secret_shapes_without_config(self):
        fakes = [
            "ghp_" + "A" * 36,
            "github_pat_" + "A" * 24,
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            ".signaturepart",
            "Authorization: Bearer "
            "abcdefghijklmnopqrstuvwxyz0123456789",
            "xoxb-" + "1" * 12,
            "sk-" + "a" * 24,
            "postgres://fakeuser:fakepass@db.example.com/app",
            "password = 'hunter2fake'",
            "FAKE_API_KEY=notreal123",
            "-----BEGIN PRIVATE KEY-----",
        ]
        config = {"sealed_task_ids": ["sealed-task-alpha"]}
        for fake in fakes:
            with self.subTest(fake=fake[:24]):
                findings = self.assert_flagged(
                    {"run.py": fake + "\n"}, "builtin_secret:",
                    config)
                for finding in findings:
                    self.assertNotIn(fake, finding)

    def test_builtin_checks_can_be_turned_off(self):
        config = {"sealed_task_ids": ["sealed-task-alpha"],
                  "use_builtin_checks": False}
        findings = self.findings_for(
            {"run.py": "ghp_" + "A" * 36 + "\n",
             ".env": "PASSWORD=hunter2fake\n"}, config)
        self.assertEqual(findings, [])
        with self.assertRaises(ValueError):
            batch_gate.load_config({"use_builtin_checks": "yes"})

    def test_builtin_only_config_is_allowed_when_explicit(self):
        config = batch_gate.load_config(
            {"use_builtin_checks": True})
        self.assertTrue(config["use_builtin_checks"])

    def test_sensitive_filenames(self):
        for name in (".env", ".env.local", "id_rsa",
                     "cert.pem", "credentials.json"):
            with self.subTest(name=name):
                self.assert_flagged({name: "x\n", "run.py": "x\n"},
                                    "sensitive_filename:")

    def test_vcs_history_variants(self):
        self.assert_flagged(
            {".GIT/config": "x\n", "run.py": "x\n"},
            "git_history:")
        self.assert_flagged(
            {".hg/store/data": "x\n", "run.py": "x\n"},
            "vcs_history:")
        self.assert_flagged(
            {".svn/entries": "x\n", "run.py": "x\n"},
            "vcs_history:")

    def test_archives_are_opened(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with zipfile.ZipFile(root / "data.zip", "w",
                                 zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("inner.txt",
                                 "sealed-task-alpha " * 20)
            findings = check(root)
            self.assertTrue(any("data.zip!inner.txt" in f
                                for f in findings), findings)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with zipfile.ZipFile(root / "data.zip", "w") as outer:
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w") as inner:
                    inner.writestr("deep.txt",
                                   "sealed-task-alpha\n")
                outer.writestr("inner.zip", buffer.getvalue())
            findings = check(root)
            self.assertTrue(any("deep.txt" in f
                                for f in findings), findings)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with tarfile.open(root / "data.tar", "w") as archive:
                payload = b"sealed-task-alpha\n"
                info = tarfile.TarInfo("inner.txt")
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
            findings = check(root)
            self.assertTrue(any("data.tar!inner.txt" in f
                                for f in findings), findings)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            (root / "data.gz").write_bytes(
                gzip.compress(b"sealed-task-alpha\n"))
            findings = check(root)
            self.assertTrue(any("data.gz" in f
                                for f in findings), findings)

    def test_archive_member_name_and_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with zipfile.ZipFile(root / "data.zip", "w") as archive:
                archive.writestr("sealed-task-alpha.txt", "x\n")
            findings = check(root)
            self.assertTrue(any("sealed_task_id_in_path" in f
                                for f in findings), findings)
            for finding in findings:
                self.assertNotIn("sealed-task-alpha", finding)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with tarfile.open(root / "data.tar", "w") as archive:
                info = tarfile.TarInfo("link.txt")
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                archive.addfile(info)
            findings = check(root)
            self.assertTrue(any(f.startswith("archive_link:")
                                for f in findings), findings)

    def test_special_file_is_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            os.mkfifo(root / "pipe")
            findings = check(root)
            self.assertTrue(any(f.startswith("special_file:")
                                for f in findings), findings)

    def test_newline_in_filename_cannot_forge_lines(self):
        findings = self.findings_for(
            {"evil\nbatch_gate: clean.txt": "sealed-task-alpha\n"})
        for finding in findings:
            self.assertNotIn("\n", finding)

    def test_no_false_positive_on_task_words(self):
        # Squashing joins words; "task-" must not become an
        # sk- token, and ordinary code must stay clean.
        findings = self.findings_for({
            "run.py": "task-alpha-beta-gamma-delta-epsilon\n"
                      "token = 'abc123'\n"
                      "basic authentication flow\n"})
        self.assertEqual(findings, [])

    def test_missing_sealed_config_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            config_path = Path(tmp) / "gate.json"
            config_path.write_text(json.dumps(
                {"secret_patterns": ["abc123"]}),
                encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = batch_gate.main(
                    [str(root), "--config", str(config_path)])
            self.assertEqual(code, 0)
            self.assertIn("warning: no sealed_task_ids",
                          err.getvalue())

    def test_unreadable_directory_is_finding(self):
        if os.geteuid() == 0:
            self.skipTest("root reads through permissions")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n",
                                     "locked/inner.txt": "x\n"})
            os.chmod(root / "locked", 0)
            try:
                findings = check(root)
            finally:
                os.chmod(root / "locked", 0o755)
            self.assertTrue(any(
                f.startswith("unreadable_directory:")
                for f in findings), findings)

    def test_archive_caps_are_findings_not_skips(self):
        config = dict(CONFIG, max_file_bytes=200)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with zipfile.ZipFile(root / "data.zip", "w",
                                 zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("big.txt", "x" * 500)
            findings = check(root, config)
            self.assertTrue(any(
                "unscanned_large_archive_member" in f
                for f in findings), findings)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, {"run.py": "x\n"})
            with zipfile.ZipFile(root / "data.zip", "w") as archive:
                for index in range(1001):
                    archive.writestr(f"f{index}.txt", "x")
            findings = check(root)
            self.assertTrue(any(f.startswith("unscanned_archive:")
                                for f in findings), findings)

    def test_sealed_id_in_folder_argument_not_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sealed-task-alpha"
            root.mkdir()
            (root / "run.py").write_text("x\n", encoding="utf-8")
            config_path = Path(tmp) / "gate.json"
            config_path.write_text(json.dumps(CONFIG),
                                   encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = batch_gate.main(
                    [str(root), "--config", str(config_path)])
            self.assertEqual(code, 0)
            self.assertNotIn("sealed-task-alpha", out.getvalue())

    def test_residual_split_with_other_separators(self):
        # Still missed, pinned on purpose: an id split by
        # characters the squash form keeps (dots, slashes,
        # underscores) isn't reconstructed. See the review.
        findings = self.findings_for(
            {"run.py": "sealed.task.alpha\n"})
        self.assertFalse(any(f.startswith("sealed_task_id")
                             for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
