#!/usr/bin/env python3
"""Offline tests for pre_upload_check.py on invented staging dirs.

UNTESTED against a real staging dir; every fixture here is made up.

Run with: python3 -m unittest test_pre_upload_check -v
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import pre_upload_check

METADATA = {
    "id": "someuser/batch-run-1",
    "title": "Batch Run 1",
    "code_file": "run_batch.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": False,
    "enable_internet": False,
    "machine_shape": "",
    "dataset_sources": [],
    "competition_sources": [],
    "kernel_sources": [],
    "model_sources": [],
}

GATE_CONFIG = {
    "forbidden_path_patterns": ["**/hidden_tests/**", "*vault*"],
    "sealed_task_ids": ["sealed-task-alpha"],
    "sealed_id_patterns": ["sealed-[0-9]+"],
    "forbidden_content_patterns": ["hidden test answers"],
    "secret_patterns": ["AKIA[0-9A-Z]{16}"],
}

CLEAN_TRAJECTORY = {
    "info": {"exit_status": "Submitted"},
    "messages": [{"role": "assistant", "content": "all done"}],
}


def make_staging(tmp, metadata=METADATA, code="print('hello')\n",
                 trajectory=CLEAN_TRAJECTORY, gate_config=GATE_CONFIG,
                 extra_files=None):
    """Invented staging dir plus a gate config next to it."""
    root = Path(tmp)
    staging = root / "staging"
    (staging / "trajectories").mkdir(parents=True)
    if metadata is not None:
        (staging / "kernel-metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8")
    if code is not None:
        (staging / "run_batch.py").write_text(code, encoding="utf-8")
    if trajectory is not None:
        text = (trajectory if isinstance(trajectory, str)
                else json.dumps(trajectory))
        (staging / "trajectories" / "run1.json").write_text(
            text, encoding="utf-8")
    for name, content in (extra_files or {}).items():
        path = staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if gate_config is not None:
        (root / "gate.json").write_text(json.dumps(gate_config),
                                        encoding="utf-8")
    return staging


def sections_by_name(staging, **kwargs):
    passed, sections = pre_upload_check.run_checks(staging, **kwargs)
    return passed, {name: (ok, lines)
                    for name, ok, lines in sections}


class PassingTests(unittest.TestCase):
    def test_clean_staging_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp)
            passed, sections = sections_by_name(staging)
            self.assertTrue(passed, sections)
            for name, (ok, _lines) in sections.items():
                self.assertTrue(ok, name)

    def test_main_prints_pass_and_exits_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = pre_upload_check.main([str(staging)])
            self.assertEqual(code, 0)
            self.assertIn("PASS", out.getvalue())

    def test_gate_config_flag_and_task_id_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, gate_config=None)
            config = Path(tmp) / "elsewhere.json"
            config.write_text(json.dumps(GATE_CONFIG),
                              encoding="utf-8")
            passed, sections = sections_by_name(
                staging, gate_config=str(config))
            self.assertTrue(passed, sections)
            _ok, lines = sections["trajectory_redactor"]
            self.assertTrue(any("task ids aren't covered" in line
                                for line in lines))


class BatchGateFailureTests(unittest.TestCase):
    def test_secret_in_code_fails_without_echoing_it(self):
        secret = "AKIA" + "A" * 16
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, code=f"key = '{secret}'\n")
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["batch_gate"]
            self.assertFalse(ok)
            self.assertTrue(any("secret" in line for line in lines))
            self.assertNotIn(secret, "\n".join(lines))

    def test_missing_gate_config_fails_not_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, gate_config=None)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["batch_gate"]
            self.assertFalse(ok)
            self.assertTrue(any("no gate config" in line
                                for line in lines))

    def test_empty_gate_config_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, gate_config={})
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["batch_gate"]
            self.assertFalse(ok)
            self.assertTrue(any("couldn't run" in line
                                for line in lines))


class TrajectoryFailureTests(unittest.TestCase):
    def test_unredacted_work_path_fails(self):
        trajectory = {"messages": [
            {"content": "cd /tmp/work-abc123/repo and run tests"}]}
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, trajectory=trajectory)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["trajectory_redactor"]
            self.assertFalse(ok)
            joined = "\n".join(lines)
            self.assertIn("work_paths: 1", joined)
            self.assertNotIn("work-abc123", joined)

    def test_task_id_fails_only_with_regex(self):
        # queue 11 redactor now flags built-in task id shapes by default (intended); this test uses a shape outside them
        trajectory = {"task": "ZZQ7-1234", "messages": []}
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, trajectory=trajectory)
            passed, _sections = sections_by_name(staging)
            self.assertTrue(passed)
            passed, sections = sections_by_name(
                staging, task_id_regex=r"ZZQ7-[0-9]+")
            self.assertFalse(passed)
            ok, lines = sections["trajectory_redactor"]
            self.assertFalse(ok)
            self.assertIn("task_ids: 1", "\n".join(lines))

    def test_no_trajectories_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, trajectory=None)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["trajectory_redactor"]
            self.assertFalse(ok)
            self.assertTrue(any("no trajectory" in line
                                for line in lines))

    def test_broken_trajectory_json_fails_not_crashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, trajectory="{not json")
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["trajectory_redactor"]
            self.assertFalse(ok)
            self.assertTrue(any("isn't readable JSON" in line
                                for line in lines))


class MetadataFailureTests(unittest.TestCase):
    def test_invalid_metadata_fails(self):
        bad = dict(METADATA, id="NoSlashHere")
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, metadata=bad)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["kernel_metadata"]
            self.assertFalse(ok)
            self.assertTrue(any("id must look like" in line
                                for line in lines))

    def test_missing_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, metadata=None)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["kernel_metadata"]
            self.assertFalse(ok)
            self.assertTrue(any("missing" in line for line in lines))

    def test_missing_code_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, code=None)
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            ok, lines = sections["kernel_metadata"]
            self.assertFalse(ok)
            self.assertTrue(any("doesn't exist" in line
                                for line in lines))


class WholeToolTests(unittest.TestCase):
    def test_missing_staging_dir_fails_not_crashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope"
            passed, sections = sections_by_name(missing)
            self.assertFalse(passed)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = pre_upload_check.main([str(missing)])
            self.assertEqual(code, 1)
            self.assertIn("FAIL", out.getvalue())

    def test_empty_staging_reports_every_missing_piece(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "staging"
            staging.mkdir()
            passed, sections = sections_by_name(staging)
            self.assertFalse(passed)
            for name, (ok, lines) in sections.items():
                self.assertFalse(ok, name)
                self.assertTrue(lines, name)

    def test_main_failure_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = make_staging(tmp, metadata=None)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = pre_upload_check.main([str(staging)])
            self.assertEqual(code, 1)
            self.assertIn("FAIL", out.getvalue())
            self.assertIn("don't upload", out.getvalue())


if __name__ == "__main__":
    unittest.main()
