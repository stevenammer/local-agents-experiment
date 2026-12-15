#!/usr/bin/env python3
"""Tests for batch_report.py. Synthetic fixtures only.

Real files are NOT OPENED here; every trajectory, receipt,
and scores CSV below is invented to the doc 44, 45, and 46
shapes, so passing here doesn't prove the tool against a
real capture.
"""

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import batch_report


def traj(exit_status="Submitted", commands=("ls", "ls"),
         obs=(10, 20), opening=(5, 5)):
    messages = [
        {"role": "system", "content": "s" * opening[0]},
        {"role": "user", "content": "u" * opening[1]},
    ]
    for index, command in enumerate(commands):
        messages.append({
            "role": "assistant", "content": "a",
            "tool_calls": [{"x": 1}],
            "extra": {"actions": [{"command": command}]},
        })
        size = obs[index] if index < len(obs) else 10
        content = size if isinstance(size, str) else "o" * size
        messages.append({"role": "user", "content": content})
    return {
        "messages": messages,
        "info": {"exit_status": exit_status,
                 "model_stats": {"api_calls": len(commands)}},
    }


def receipt(tasks=None):
    if tasks is None:
        tasks = {
            "T1": {"rc": 0, "patch_bytes": 120, "minutes": 9.5},
            "T2": {"rc": 1, "patch_bytes": 0, "minutes": 21},
        }
    return {
        "steps": 40, "passed": 1, "total_min": 30.5,
        "tasks": tasks, "t4k_applied": False,
        "f4_applied": True, "f4_base_sha": "aaa",
        "f4_new_sha": "bbb",
        "mini_swe_agent_version": "x", "vram_after_load": 123,
    }


def scores_csv(rows=(("v12", "T1", 0), ("v12", "T2", 1)),
               header="run,task,vault_rc"):
    lines = [header]
    for run, task, vault in rows:
        lines.append(f"{run},{task},{vault}")
    return "\n".join(lines) + "\n"


class BatchCase(unittest.TestCase):
    def run_batch(self, files, csv_text=None, extra_args=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        run_dir = root / "run"
        run_dir.mkdir()
        for name, data in files.items():
            path = run_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, str):
                path.write_text(data, encoding="utf-8")
            else:
                path.write_text(json.dumps(data),
                                encoding="utf-8")
        csv_path = root / "scores.csv"
        csv_path.write_text(
            scores_csv() if csv_text is None else csv_text,
            encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = batch_report.main(
                [str(run_dir), str(csv_path), *extra_args])
        return code, out.getvalue(), err.getvalue()

    def happy_files(self):
        return {
            "canary-receipt.json": receipt(),
            "T1.json": traj(),
            "T2.json": traj(
                exit_status="ContextWindowExceededError",
                commands=("ls",), obs=(100,)),
        }


class TestHappyPath(BatchCase):
    def test_exact_lines_and_self_check(self):
        code, out, err = self.run_batch(self.happy_files())
        self.assertEqual(code, 0, err)
        # T1 mean: (5 + 5 + 10 + 20) / 4 = 10.0, opening in.
        self.assertIn(
            "T1: vault_rc=0 rc=0 patch_bytes=120 minutes=9.5 "
            "exit_status=Submitted steps=2 overflow=no "
            "mean_obs_chars=10.0 reread_events=0", out)
        # T2 mean: (5 + 5 + 100) / 3 = 36.7.
        self.assertIn(
            "T2: vault_rc=1 rc=1 patch_bytes=0 minutes=21 "
            "exit_status=ContextWindowExceededError steps=1 "
            "overflow=yes mean_obs_chars=36.7 reread_events=0",
            out)
        self.assertIn(
            "self_check=ok tasks=2 vault_passes=1 "
            "overflow_tasks=1 reread_events_total=0 "
            "unmatched_trajectories=0 "
            "unmatched_receipt_tasks=0 "
            "unmatched_score_tasks=0 "
            "skipped_non_trajectory_json=0 "
            "steps_disagreements=0 counts_consistent=yes", out)
        self.assertEqual(out.strip().splitlines()[-1][:10],
                         "self_check")
        self.assertNotIn("aaa", out)

    def test_three_tasks_vault_passes_counted(self):
        files = self.happy_files()
        files["canary-receipt.json"] = receipt(tasks={
            "T1": {"rc": 0, "patch_bytes": 120, "minutes": 9.5},
            "T2": {"rc": 1, "patch_bytes": 0, "minutes": 21},
            "T3": {"rc": 0, "patch_bytes": 55, "minutes": 4},
        })
        files["T3.json"] = traj(commands=("ls",), obs=(30,))
        code, out, _ = self.run_batch(files, scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "T2", 2),
            ("v12", "T3", 0))))
        self.assertEqual(code, 0)
        self.assertIn("tasks=3 vault_passes=2", out)

    def test_mean_obs_chars_arithmetic(self):
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 0, "patch_bytes": 1,
                       "minutes": 1}}),
            "T1.json": traj(commands=("ls", "ls", "ls"),
                            obs=(10, 20, 30), opening=(2, 4)),
        }
        code, out, _ = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 0),)))
        self.assertEqual(code, 0)
        # (2 + 4 + 10 + 20 + 30) / 5 = 13.2.
        self.assertIn("mean_obs_chars=13.2", out)
        self.assertIn("steps=3", out)

    def test_stem_suffix_join(self):
        files = {
            "canary-receipt.json": receipt(),
            "run-T1.json": traj(),
            "x_T2.traj.json": traj(),
        }
        code, out, _ = self.run_batch(files)
        self.assertEqual(code, 0)
        self.assertIn("run-T1: vault_rc=0", out)
        self.assertIn("x_T2.traj: vault_rc=1", out)

    def test_nested_trajectory_found(self):
        files = {
            "canary-receipt.json": receipt(),
            "deep/nested/T1.json": traj(),
            "T2.json": traj(),
        }
        code, out, _ = self.run_batch(files)
        self.assertEqual(code, 0)
        self.assertIn("T1: vault_rc=0", out)

    def test_negative_vault_rc_is_not_a_pass(self):
        code, out, _ = self.run_batch(self.happy_files(),
                                      scores_csv(rows=(
                                          ("v12", "T1", -9),
                                          ("v12", "T2", 0))))
        self.assertEqual(code, 0)
        self.assertIn("T1: vault_rc=-9", out)
        self.assertIn("vault_passes=1", out)

    def test_non_trajectory_json_skipped_and_counted(self):
        files = self.happy_files()
        files["notes.json"] = {"hello": "world"}
        files["list.json"] = [1, 2, 3]
        code, out, _ = self.run_batch(files)
        # A top-level list is a trajectory to both siblings,
        # with zero observations, so only notes.json skips
        # cleanly here; use a dict-only variant for exit 0.
        self.assertIn("skipped_non_trajectory_json=1", out)
        files = self.happy_files()
        files["notes.json"] = {"hello": "world"}
        code, out, _ = self.run_batch(files)
        self.assertEqual(code, 0)
        self.assertIn("skipped_non_trajectory_json=1", out)
        self.assertIn("self_check=ok", out)


class TestRereadAndLeaks(BatchCase):
    def test_reread_events_counted_and_secret_absent(self):
        secret_file = "SECRETFILE_xyz.py"
        secret_text = "SECRETCONTENT_abc"
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 0, "patch_bytes": 1,
                       "minutes": 1}}),
            "T1.json": traj(
                commands=(f"cat {secret_file}",
                          f"cat other.py",
                          f"cat {secret_file}"),
                obs=(secret_text, 10, 10)),
        }
        code, out, err = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 0),)))
        self.assertEqual(code, 0, err)
        self.assertIn("reread_events=1", out)
        self.assertIn("reread_events_total=1", out)
        self.assertNotIn(secret_file, out + err)
        self.assertNotIn(secret_text, out + err)
        self.assertNotIn("other.py", out + err)

    def test_exit_status_free_text_sanitized(self):
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 1, "patch_bytes": 0,
                       "minutes": 1}}),
            "T1.json": traj(
                exit_status="blew up reading SECRETFILE_xyz.py",
                commands=("ls",), obs=(10,)),
        }
        code, out, err = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 1),)))
        self.assertEqual(code, 0)
        self.assertIn("exit_status=other", out)
        self.assertNotIn("SECRETFILE", out + err)
        self.assertIn("overflow=no", out)

    def test_reread_check_failure_fails_task_closed(self):
        with mock.patch.object(
                batch_report.reread_detector, "check_result",
                return_value=(True, False, True)):
            code, out, _ = self.run_batch(self.happy_files())
        self.assertEqual(code, 2)
        self.assertIn("reread_events=unknown", out)
        self.assertIn("reread_events_total=0", out)
        self.assertIn("self_check=fail", out)

    def test_steps_disagreement_counted(self):
        # A tool message naming the overflow in its error
        # field cuts the reread tool off, but isn't a marker
        # for run_digest, so the step counts disagree.
        data = traj(
            exit_status="ContextWindowExceededError",
            commands=("ls", "ls"), obs=(10, 10))
        data["messages"].insert(4, {
            "role": "tool", "content": "x" * 10,
            "error": "ContextWindowExceededError"})
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 1, "patch_bytes": 0,
                       "minutes": 1}}),
            "T1.json": data,
        }
        code, out, _ = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 1),)))
        self.assertEqual(code, 2)
        self.assertIn("steps=2", out)
        self.assertIn("steps_disagreements=1", out)
        self.assertIn("overflow=yes", out)


class TestRunSelectionAndCsv(BatchCase):
    def test_run_flag_selects_rows(self):
        csv_text = scores_csv(rows=(
            ("v11", "T1", 1), ("v11", "T2", 1),
            ("v12", "T1", 0), ("v12", "T2", 1)))
        code, out, _ = self.run_batch(
            self.happy_files(), csv_text,
            extra_args=("--run", "v12"))
        self.assertEqual(code, 0)
        self.assertIn("T1: vault_rc=0", out)
        self.assertIn("vault_passes=1", out)

    def test_multi_run_without_flag_fails_closed(self):
        csv_text = scores_csv(rows=(
            ("v11", "T1", 1), ("v12", "T1", 0),
            ("v13", "T1", 0)))
        code, out, err = self.run_batch(
            self.happy_files(), csv_text)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("3 runs", err)
        self.assertIn("--run", err)

    def test_single_run_is_the_default(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            scores_csv(rows=(("only", "T1", 0),
                             ("only", "T2", 1))))
        self.assertEqual(code, 0)
        self.assertIn("self_check=ok", out)

    def test_run_flag_with_no_rows_fails(self):
        code, out, err = self.run_batch(
            self.happy_files(), extra_args=("--run", "v99"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("no rows", err)

    def test_duplicate_score_row_fails(self):
        csv_text = scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "T1", 1),
            ("v12", "T2", 1)))
        code, out, err = self.run_batch(
            self.happy_files(), csv_text)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("twice", err)

    def test_bad_vault_rc_fails(self):
        for bad in ("1.5", "pass", "", "0x0", "1_0"):
            with self.subTest(bad=bad):
                csv_text = ("run,task,vault_rc\n"
                            f"v12,T1,{bad}\nv12,T2,1\n")
                code, out, _ = self.run_batch(
                    self.happy_files(), csv_text)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")

    def test_missing_column_fails(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            "run,task\nv12,T1\nv12,T2\n")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_extra_column_fails(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            "run,task,vault_rc,note\nv12,T1,0,x\nv12,T2,1,y\n")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_header_any_order_ok(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            "task,vault_rc,run\nT1,0,v12\nT2,1,v12\n")
        self.assertEqual(code, 0)
        self.assertIn("T1: vault_rc=0", out)

    def test_extra_field_in_row_fails(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            "run,task,vault_rc\nv12,T1,0,extra\nv12,T2,1\n")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_empty_run_or_task_fails(self):
        for csv_text in ("run,task,vault_rc\n,T1,0\nv12,T2,1\n",
                         "run,task,vault_rc\nv12,,0\nv12,T2,1\n"):
            with self.subTest(csv_text=csv_text):
                code, out, _ = self.run_batch(
                    self.happy_files(), csv_text)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")

    def test_empty_csv_fails(self):
        for csv_text in ("", "run,task,vault_rc\n"):
            with self.subTest(csv_text=csv_text):
                code, out, _ = self.run_batch(
                    self.happy_files(), csv_text)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")


class TestIncompleteJoins(BatchCase):
    def test_unmatched_score_task_prints_unknown_line(self):
        csv_text = scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "T2", 1),
            ("v12", "T9", 0)))
        code, out, _ = self.run_batch(
            self.happy_files(), csv_text)
        self.assertEqual(code, 2)
        self.assertIn(
            "T9: vault_rc=0 rc=unknown patch_bytes=unknown "
            "minutes=unknown exit_status=unknown "
            "steps=unknown overflow=unknown "
            "mean_obs_chars=unknown reread_events=unknown",
            out)
        self.assertIn("tasks=3", out)
        self.assertIn("unmatched_score_tasks=1", out)
        self.assertIn("counts_consistent=yes", out)
        self.assertIn("self_check=fail", out)

    def test_trajectory_without_score_row(self):
        code, out, _ = self.run_batch(
            self.happy_files(),
            scores_csv(rows=(("v12", "T1", 0),)))
        self.assertEqual(code, 2)
        self.assertIn("T2: vault_rc=unknown rc=1", out)
        self.assertIn("unmatched_trajectories=1", out)

    def test_missing_receipt(self):
        files = {"T1.json": traj(), "T2.json": traj()}
        code, out, err = self.run_batch(files)
        self.assertEqual(code, 2)
        self.assertIn("T1: vault_rc=0 rc=unknown "
                      "patch_bytes=unknown minutes=unknown",
                      out)
        self.assertIn("unmatched_trajectories=2", out)
        self.assertIn("unmatched_receipt_tasks=0", out)
        self.assertIn("missing", err)

    def test_malformed_receipt_still_prints_lines(self):
        files = self.happy_files()
        files["canary-receipt.json"] = {"tasks": "nope"}
        code, out, _ = self.run_batch(files)
        self.assertEqual(code, 2)
        self.assertIn("T1: vault_rc=0 rc=unknown", out)
        self.assertIn("self_check=fail", out)

    def test_unmatched_receipt_and_score_merge_on_exact(self):
        files = self.happy_files()
        files["canary-receipt.json"] = receipt(tasks={
            "T1": {"rc": 0, "patch_bytes": 120, "minutes": 9.5},
            "T2": {"rc": 1, "patch_bytes": 0, "minutes": 21},
            "T3": {"rc": 0, "patch_bytes": 55, "minutes": 4},
        })
        csv_text = scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "T2", 1),
            ("v12", "T3", 0)))
        code, out, _ = self.run_batch(files, csv_text)
        self.assertEqual(code, 2)
        self.assertIn(
            "T3: vault_rc=0 rc=0 patch_bytes=55 minutes=4 "
            "exit_status=unknown steps=unknown "
            "overflow=unknown", out)
        self.assertIn("tasks=3", out)
        self.assertIn("unmatched_receipt_tasks=1", out)
        self.assertIn("unmatched_score_tasks=1", out)
        self.assertIn("counts_consistent=yes", out)

    def test_ambiguous_receipt_join_fails(self):
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 0, "patch_bytes": 1,
                       "minutes": 1},
                "run-T1": {"rc": 0, "patch_bytes": 2,
                           "minutes": 2}}),
            "run-T1.json": traj(),
        }
        code, out, err = self.run_batch(
            files, scores_csv(rows=(("v12", "run-T1", 0),)))
        self.assertEqual(code, 2)
        self.assertIn("run-T1: vault_rc=0 rc=unknown", out)
        self.assertIn("unmatched_receipt_tasks=2", out)
        self.assertIn("not guessing", err)

    def test_ambiguous_score_join_fails(self):
        files = {
            "canary-receipt.json": receipt(tasks={
                "run-T1": {"rc": 0, "patch_bytes": 1,
                           "minutes": 1}}),
            "run-T1.json": traj(),
        }
        csv_text = scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "run-T1", 1)))
        code, out, err = self.run_batch(files, csv_text)
        self.assertEqual(code, 2)
        self.assertIn("run-T1: vault_rc=unknown rc=0", out)
        self.assertIn("unmatched_score_tasks=2", out)
        self.assertIn("not guessing", err)

    def test_double_claim_fails_second_stem(self):
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 0, "patch_bytes": 1,
                       "minutes": 1}}),
            "a-T1.json": traj(),
            "b-T1.json": traj(),
        }
        code, out, _ = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 0),)))
        self.assertEqual(code, 2)
        self.assertIn("a-T1: vault_rc=0 rc=0", out)
        self.assertIn("b-T1: vault_rc=unknown rc=unknown", out)
        self.assertIn("unmatched_trajectories=1", out)

    def test_duplicate_stems_fail_for_that_stem(self):
        files = {
            "canary-receipt.json": receipt(),
            "one/T1.json": traj(),
            "two/T1.json": traj(),
            "T2.json": traj(),
        }
        code, out, err = self.run_batch(files)
        self.assertEqual(code, 2)
        self.assertNotIn("T1: vault_rc=0 rc=0 patch_bytes=120 "
                         "minutes=9.5 exit_status=Submitted",
                         out)
        self.assertIn("T1: vault_rc=0 rc=0 patch_bytes=120 "
                      "minutes=9.5 exit_status=unknown", out)
        self.assertIn("share one stem", err)
        self.assertIn("tasks=2", out)

    def test_invalid_json_good_lines_still_print(self):
        files = self.happy_files()
        files["broken.json"] = "{not json"
        code, out, err = self.run_batch(files)
        self.assertEqual(code, 2)
        self.assertIn("T1: vault_rc=0", out)
        self.assertIn("T2: vault_rc=1", out)
        self.assertIn("broken: unreadable or invalid JSON", err)
        self.assertIn("self_check=fail", out)
        self.assertIn("counts_consistent=yes", out)

    def test_zero_observations_fails(self):
        data = {"messages": [
            {"role": "assistant", "content": "a",
             "extra": {"actions": [{"command": "ls"}]}}],
            "info": {"exit_status": "Submitted"}}
        files = {
            "canary-receipt.json": receipt(tasks={
                "T1": {"rc": 0, "patch_bytes": 1,
                       "minutes": 1}}),
            "T1.json": data,
        }
        code, out, err = self.run_batch(
            files, scores_csv(rows=(("v12", "T1", 0),)))
        self.assertEqual(code, 2)
        self.assertIn("mean_obs_chars=unknown", out)
        self.assertIn("no observations", err)

    def test_self_check_counts_mixed(self):
        files = self.happy_files()
        files["notes.json"] = {"x": 1}
        csv_text = scores_csv(rows=(
            ("v12", "T1", 0), ("v12", "T9", 0)))
        code, out, _ = self.run_batch(files, csv_text)
        self.assertEqual(code, 2)
        # T2 has a receipt row but no score row; T9 is an
        # unmatched score row; notes.json is skipped.
        self.assertIn(
            "self_check=fail tasks=3 vault_passes=2 "
            "overflow_tasks=1 reread_events_total=0 "
            "unmatched_trajectories=1 "
            "unmatched_receipt_tasks=0 "
            "unmatched_score_tasks=1 "
            "skipped_non_trajectory_json=1 "
            "steps_disagreements=0 counts_consistent=yes", out)


class TestFatalInputs(BatchCase):
    def test_missing_run_dir_no_partial_report(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        csv_path = root / "scores.csv"
        csv_path.write_text(scores_csv(), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = batch_report.main(
                [str(root / "nope"), str(csv_path)])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn(str(root), err.getvalue())

    def test_missing_scores_csv_no_partial_report(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = batch_report.main(
                [str(root), str(root / "nope.csv")])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn(str(root), err.getvalue())


class TestImportFailure(unittest.TestCase):
    def run_copied(self, extra_files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copy(Path(batch_report.__file__),
                    root / "batch_report.py")
        for name, text in extra_files.items():
            (root / name).write_text(text, encoding="utf-8")
        run_dir = root / "run"
        run_dir.mkdir()
        (run_dir / "T1.json").write_text(
            json.dumps(traj()), encoding="utf-8")
        csv_path = root / "scores.csv"
        csv_path.write_text(scores_csv(), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(root / "batch_report.py"),
             str(run_dir), str(csv_path)],
            capture_output=True, text=True, cwd=str(root))

    def test_alone_copy_fails_closed(self):
        result = self.run_copied({})
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("can't import run_digest and "
                      "reread_detector", result.stderr)
        self.assertNotIn("vault_rc=", result.stdout)

    def test_stub_missing_functions_fails_closed(self):
        result = self.run_copied({
            "run_digest.py": "RECEIPT_NAME = 'x.json'\n",
            "reread_detector.py": "",
        })
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("missing required function",
                      result.stderr)


if __name__ == "__main__":
    unittest.main()
