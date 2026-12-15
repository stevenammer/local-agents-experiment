#!/usr/bin/env python3
"""Tests for trajectory_redactor.py.

Run with: python3 -m unittest test_trajectory_redactor -v
"""

import base64
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import trajectory_redactor as redactor

SAMPLE = {
    "task": "TASK-1234",
    "info": {"exit_status": "Submitted", "steps": 12,
             "cost": 0.5, "ok": True, "note": None},
    "messages": [
        {"role": "user",
         "content": "work in /tmp/work-abc123/repo and run "
                    "test_hidden_edge_case"},
        {"role": "assistant",
         "content": "cd /tmp/work-abc123/repo; pytest "
                    "tests/test_hidden_edge_case.py"},
    ],
    "/tmp/work-abc123/repo": {"seen": True},
}


def shape(value):
    """Structure fingerprint: types, key counts, list lengths."""
    if isinstance(value, dict):
        return ("dict", len(value),
                tuple(shape(item) for item in value.values()))
    if isinstance(value, list):
        return ("list", len(value),
                tuple(shape(item) for item in value))
    return type(value).__name__


class RedactTest(unittest.TestCase):
    def specs(self):
        return redactor.build_patterns(task_id_regex=r"TASK-\d+")

    def test_defaults_and_task_ids(self):
        redacted, counts = redactor.redact(SAMPLE, self.specs())
        text = json.dumps(redacted)
        self.assertNotIn("/tmp/work-", text)
        self.assertNotIn("TASK-1234", text)
        self.assertNotIn("test_hidden_edge_case", text)
        self.assertEqual(counts["task_ids"], 1)
        # Two messages plus the dict key.
        self.assertEqual(counts["work_paths"], 3)
        self.assertEqual(counts["hidden_tests"], 2)

    def test_shape_preserved_and_input_untouched(self):
        original = copy.deepcopy(SAMPLE)
        redacted, _counts = redactor.redact(SAMPLE, self.specs())
        self.assertEqual(shape(redacted), shape(SAMPLE))
        self.assertEqual(SAMPLE, original)
        self.assertEqual(redacted["info"]["steps"], 12)
        self.assertEqual(redacted["info"]["cost"], 0.5)
        self.assertIs(redacted["info"]["ok"], True)
        self.assertIsNone(redacted["info"]["note"])

    def test_counts_never_hold_values(self):
        _redacted, counts = redactor.redact(SAMPLE, self.specs())
        rendered = redactor.format_counts(counts)
        self.assertNotIn("TASK-1234", rendered)
        self.assertNotIn("work-abc123", rendered)
        self.assertIn("total: 6", rendered)

    def test_key_collision_keeps_both_entries(self):
        data = {"/tmp/work-aaa/x": 1, "/tmp/work-bbb/y": 2}
        redacted, counts = redactor.redact(
            data, redactor.build_patterns())
        self.assertEqual(len(redacted), 2)
        self.assertEqual(sorted(redacted.values()), [1, 2])
        self.assertEqual(counts["work_paths"], 2)
        self.assertTrue(any(key.endswith("[2]")
                            for key in redacted))

    def test_builtin_task_id_shapes_without_configured_regex(self):
        # Behavior change in queue 11: two narrow id shapes are
        # built in, so TASK-1234 no longer passes through. Ids in
        # other shapes still do, which is why the CLI warns when
        # no task-id pattern is configured.
        redacted, counts = redactor.redact(
            SAMPLE, redactor.build_patterns())
        self.assertEqual(redacted["task"],
                         "[REDACTED:task_id_shapes]")
        self.assertEqual(counts["task_id_shapes"], 1)
        self.assertNotIn("task_ids", counts)
        redacted, _counts = redactor.redact(
            {"task": "other-777"}, redactor.build_patterns())
        self.assertEqual(redacted["task"], "other-777")

    def test_file_patterns_run_before_defaults(self):
        specs = redactor.build_patterns(file_patterns=[
            redactor.PatternSpec(name="whole_path",
                                 pattern=r"/tmp/work-\S+")])
        _redacted, counts = redactor.redact(SAMPLE, specs)
        self.assertEqual(counts["whole_path"], 3)
        self.assertEqual(counts["work_paths"], 0)

    def test_literal_and_custom_replacement(self):
        spec = redactor.PatternSpec(
            name="exact", pattern="a+b", literal=True,
            replacement=r"[X\1]")
        text, hits = spec.redact_string("a+b and aaab")
        self.assertEqual(hits, 1)
        # Replacement is literal: \1 doesn't act as a group ref.
        self.assertEqual(text, r"[X\1] and aaab")

    def test_duplicate_names_rejected(self):
        with self.assertRaises(ValueError):
            redactor.build_patterns(file_patterns=[
                redactor.PatternSpec(name="work_paths",
                                     pattern="x")])
        with self.assertRaises(ValueError):
            redactor.build_patterns(use_defaults=False)

    def test_bad_pattern_spec(self):
        with self.assertRaises(ValueError):
            redactor.PatternSpec(name="broken", pattern="([")
        with self.assertRaises(ValueError):
            redactor.PatternSpec(name="", pattern="x")
        with self.assertRaises(ValueError):
            redactor.PatternSpec(name="empty", pattern="")


class LoadPatternsTest(unittest.TestCase):
    def write(self, directory, text):
        path = Path(directory) / "patterns.json"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_example_format(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.write(directory, json.dumps({"patterns": [
                {"name": "task_ids", "pattern": r"TASK-\d+"},
                {"name": "hidden_tests",
                 "pattern": "test_secret_case", "literal": True},
                {"name": "hostnames", "pattern": r"\b\w+\.internal\b",
                 "replacement": "[HOST]"},
            ]}))
            specs = redactor.load_patterns(path)
        self.assertEqual([spec.name for spec in specs],
                         ["task_ids", "hidden_tests", "hostnames"])
        self.assertEqual(specs[2].replacement_text, "[HOST]")
        self.assertEqual(specs[0].replacement_text,
                         "[REDACTED:task_ids]")

    def test_malformed_files(self):
        cases = [
            "not json",
            json.dumps([{"name": "x", "pattern": "y"}]),
            json.dumps({"patterns": [{"name": "x"}]}),
            json.dumps({"patterns": [
                {"name": "x", "pattern": "y", "bogus": 1}]}),
            json.dumps({"patterns": [
                {"name": "x", "pattern": "y", "literal": "yes"}]}),
            json.dumps({"patterns": ["nope"]}),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for text in cases:
                with self.assertRaises(ValueError, msg=text):
                    redactor.load_patterns(self.write(directory, text))
            with self.assertRaises(ValueError):
                redactor.load_patterns(
                    str(Path(directory) / "missing.json"))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.input = Path(self.directory.name) / "traj.json"
        self.input.write_text(json.dumps(SAMPLE), encoding="utf-8")
        self.original = self.input.read_text(encoding="utf-8")

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = redactor.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_stdout_is_json_counts_on_stderr_input_untouched(self):
        code, out, err = self.run_cli(
            [str(self.input), "--task-id-regex", r"TASK-\d+"])
        self.assertEqual(code, 0)
        redacted = json.loads(out)
        self.assertNotIn("/tmp/work-", out)
        self.assertEqual(shape(redacted), shape(SAMPLE))
        self.assertIn("work_paths: 3", err)
        self.assertNotIn("TASK-1234", err)
        self.assertEqual(self.input.read_text(encoding="utf-8"),
                         self.original)

    def test_out_file_input_untouched(self):
        target = Path(self.directory.name) / "clean.json"
        code, out, _err = self.run_cli(
            [str(self.input), "--out", str(target)])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertNotIn("/tmp/work-",
                         target.read_text(encoding="utf-8"))
        self.assertEqual(self.input.read_text(encoding="utf-8"),
                         self.original)

    def test_out_pointing_at_input_refused(self):
        code, _out, err = self.run_cli(
            [str(self.input), "--out", str(self.input)])
        self.assertEqual(code, 2)
        self.assertIn("--in-place", err)
        self.assertEqual(self.input.read_text(encoding="utf-8"),
                         self.original)

    def test_in_place_is_the_only_overwrite(self):
        code, _out, _err = self.run_cli(
            [str(self.input), "--in-place"])
        self.assertEqual(code, 0)
        self.assertNotIn("/tmp/work-",
                         self.input.read_text(encoding="utf-8"))

    def test_in_place_and_out_conflict(self):
        code, _out, err = self.run_cli(
            [str(self.input), "--in-place", "--out", "x.json"])
        self.assertEqual(code, 2)
        self.assertIn("can't be combined", err)
        self.assertEqual(self.input.read_text(encoding="utf-8"),
                         self.original)

    def test_report_file_counts_only(self):
        report = Path(self.directory.name) / "counts.json"
        code, _out, err = self.run_cli(
            [str(self.input), "--report", str(report),
             "--task-id-regex", r"TASK-\d+"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["counts"]["task_ids"], 1)
        self.assertEqual(data["total"], 6)
        self.assertNotIn("TASK-1234",
                         report.read_text(encoding="utf-8"))

    def test_patterns_file_and_no_defaults(self):
        patterns = Path(self.directory.name) / "patterns.json"
        patterns.write_text(json.dumps({"patterns": [
            {"name": "task_ids", "pattern": r"TASK-\d+"}]}),
            encoding="utf-8")
        code, out, err = self.run_cli(
            [str(self.input), "--patterns", str(patterns),
             "--no-defaults"])
        self.assertEqual(code, 0)
        self.assertNotIn("TASK-1234", out)
        # Built-ins off, so paths remain: that's the documented
        # trade of --no-defaults.
        self.assertIn("/tmp/work-", out)
        self.assertIn("task_ids: 1", err)
        self.assertNotIn("work_paths", err)

    def test_stdin(self):
        with mock.patch("sys.stdin",
                        io.StringIO(json.dumps(SAMPLE))):
            code, out, _err = self.run_cli(["-"])
        self.assertEqual(code, 0)
        self.assertNotIn("/tmp/work-", out)

    def test_bad_input_json(self):
        bad = Path(self.directory.name) / "bad.json"
        bad.write_text("{nope", encoding="utf-8")
        code, _out, err = self.run_cli([str(bad)])
        self.assertEqual(code, 2)
        self.assertIn("isn't valid JSON", err)


class AdversarialTest(unittest.TestCase):
    """Cases the queue 9 defaults passed through. Values invented."""

    def redact_text(self, text, specs=None):
        redacted, counts = redactor.redact(
            {"v": text}, specs or redactor.build_patterns())
        return redacted["v"], counts

    def assert_gone(self, text, needle, category=None):
        out, counts = self.redact_text(text)
        self.assertNotIn(needle, out, f"{needle!r} survived in {out!r}")
        if category:
            self.assertGreaterEqual(counts[category], 1)
        return out

    def test_emails_plus_tags_and_subdomains(self):
        self.assert_gone(
            "mail fake.user+tag@mail.example.co.uk please",
            "fake.user", "emails")
        self.assert_gone("fake.user%40example.com",
                         "fake.user", "emails")
        self.assert_gone("fake.user%40example%2Ecom",
                         "fake.user", "emails")

    def test_home_paths_all_oses(self):
        cases = [
            "/home/fakeuser/project/secret.txt",
            "/Users/fakeuser/project/secret.txt",
            "/root/.ssh/id_fake",
            "C:\\Users\\fakeuser\\secret.txt",
            "C:/Users/fakeuser/secret.txt",
            "~/notes/secret.txt",
            "~fakeuser/secret.txt",
            "\\\\fakeserver\\share\\secret.txt",
            "\\/home\\/fakeuser\\/secret.txt",
            "\\u002fhome\\u002ffakeuser\\u002fsecret.txt",
            "%2Fhome%2Ffakeuser%2Fsecret.txt",
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assert_gone("see " + case + " end",
                                 "fakeuser", "home_paths")

    def test_work_path_variants(self):
        for case in ("/tmp/work_abc123/repo",
                     "/private/tmp/work-abc123/repo",
                     "/var/folders/xx/yy/T/work-abc123",
                     "%2Ftmp%2Fwork-abc123%2Frepo"):
            with self.subTest(case=case):
                self.assert_gone("cd " + case, "abc123",
                                 "work_paths")

    def test_token_shapes(self):
        fakes = [
            "ghp_" + "A" * 36,
            "github_pat_" + "A" * 24,
            "AKIA" + "A" * 16,
            "ASIA" + "A" * 16,
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            ".signaturepart",
            "Bearer abcdefghijklmnopqrstuvwxyz0123456789",
            "Basic ZmFrZXVzZXI6ZmFrZXBhc3M=",
            "xoxb-" + "1" * 12,
            "sk-" + "a" * 24,
            "AIza" + "A" * 35,
        ]
        for fake in fakes:
            with self.subTest(fake=fake[:20]):
                self.assert_gone("value " + fake, fake, "secrets")

    def test_private_key_block_and_assignments(self):
        block = ("-----BEGIN RSA PRIVATE KEY-----\nFAKEFAKE\n"
                 "-----END RSA PRIVATE KEY-----")
        out = self.assert_gone(block, "FAKEFAKE", "secrets")
        self.assertNotIn("PRIVATE KEY", out)
        self.assert_gone("password = 'hunter2fake'",
                         "hunter2fake", "secrets")
        self.assert_gone("FAKE_API_KEY=notreal123",
                         "notreal123", "secrets")
        out = self.assert_gone(
            "postgres://fakeuser:fakepass@db.example.com:5432/app",
            "fakepass", "secrets")
        self.assertNotIn("db.example.com", out)

    def test_hidden_test_case_and_hyphen_variants(self):
        for name in ("hidden-test-foo", "Test_Hidden_Bar",
                     "tests_hidden_baz", "HIDDEN_TEST_QUX"):
            with self.subTest(name=name):
                self.assert_gone("run " + name, name, "hidden_tests")

    def test_task_id_shapes(self):
        self.assert_gone("id fakeowner__fakerepo-1234",
                         "fakeowner", "task_id_shapes")
        self.assert_gone("id TASK-9999", "TASK-9999",
                         "task_id_shapes")

    def test_encoded_blobs(self):
        blob = base64.b64encode(
            b"fake.user@example.com").decode()
        self.assert_gone("encoded " + blob, blob, "encoded")
        hexed = b"fake.user@example.com".hex()
        self.assert_gone("hex " + hexed, hexed, "encoded")
        token_blob = base64.b64encode(
            ("ghp_" + "A" * 36).encode()).decode()
        self.assert_gone("encoded " + token_blob, token_blob,
                         "encoded")

    def test_zero_width_inside_email(self):
        self.assert_gone("fake.user\u200b@example.com",
                         "fake.user", "emails")

    def test_no_false_positives_on_ordinary_text(self):
        text = ("token = 'abc123'; task-alpha-beta-gamma-delta; "
                "basic authentication flow; pkg@1.2.3; "
                "see /usr/local/bin and example.com/home/page")
        out, counts = self.redact_text(text)
        self.assertEqual(counts["secrets"], 0)
        self.assertEqual(counts["emails"], 0)
        self.assertIn("basic authentication", out)
        self.assertIn("pkg@1.2.3", out)

    def test_missing_task_id_pattern_warns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "traj.json"
            path.write_text(json.dumps(SAMPLE), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = redactor.main([str(path)])
            self.assertEqual(code, 0)
            self.assertIn("warning: no --task-id-regex",
                          err.getvalue())
            self.assertNotIn("TASK-1234", out.getvalue())

    def test_keys_redacted_for_new_categories(self):
        data = {"fake.user@example.com": 1,
                "/home/fakeuser/x": 2}
        redacted, counts = redactor.redact(
            data, redactor.build_patterns())
        text = json.dumps(redacted)
        self.assertNotIn("fake.user", text)
        self.assertNotIn("fakeuser", text)
        self.assertEqual(counts["emails"], 1)
        self.assertEqual(counts["home_paths"], 1)

    def test_residual_split_across_strings(self):
        # Still missed, pinned on purpose: redaction is per
        # string, so a token split across two strings survives
        # in pieces. See the review.
        data = {"a": "ghp_" + "A" * 18, "b": "A" * 18}
        redacted, _counts = redactor.redact(
            data, redactor.build_patterns())
        self.assertIn("ghp_", redacted["a"])

    def test_residual_obfuscated_email(self):
        # Still missed: "name [at] example [dot] com" prose
        # obfuscation isn't matched. See the review.
        out, _counts = self.redact_text(
            "fake.user [at] example [dot] com")
        self.assertIn("fake.user", out)


if __name__ == "__main__":
    unittest.main()
