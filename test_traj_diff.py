#!/usr/bin/env python3
"""Offline tests for traj_diff.py. Fixtures are inline dicts."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traj_diff as td

HERE = os.path.dirname(os.path.abspath(__file__))

PATCH_A = (
    "diff --git a/src/a.py b/src/a.py\n"
    "--- a/src/a.py\n"
    "+++ b/src/a.py\n"
    "@@ -1,2 +1,2 @@\n"
    "-old line\n"
    "+new line\n"
    "diff --git a/src/b.py b/src/b.py\n"
    "--- a/src/b.py\n"
    "+++ b/src/b.py\n"
    "@@ -1 +1 @@\n"
    "-x = 1\n"
    "+x = 2\n"
)
PATCH_B = (
    "diff --git a/src/a.py b/src/a.py\n"
    "--- a/src/a.py\n"
    "+++ b/src/a.py\n"
    "@@ -1,2 +1,2 @@\n"
    "-old line\n"
    "+new line\n"
    "diff --git a/src/c.py b/src/c.py\n"
    "--- a/src/c.py\n"
    "+++ b/src/c.py\n"
    "@@ -1 +1 @@\n"
    "-y = 1\n"
    "+y = 3\n"
)


def traj(commands, patch=None, task_id="task-1", exit_status="Submitted"):
    messages = [
        {"role": "system", "content": "You are an agent."},
        {"role": "user", "content": "Fix the bug."},
    ]
    for command in commands:
        messages.append({
            "role": "assistant",
            "content": "thinking",
            "extra": {"actions": [{"command": command}]},
        })
        messages.append({
            "role": "user",
            "content": '{"returncode": 0, "output": "ok"}',
        })
    info = {"exit_status": exit_status, "instance_id": task_id}
    if patch is not None:
        info["submission"] = patch
    return {
        "trajectory_format": "mini-swe-agent-1.1",
        "info": info,
        "messages": messages,
    }


class TestCountsAndDivergence(unittest.TestCase):
    def test_identical_runs(self):
        data = traj(["ls", "cat src/a.py", "python3 -m pytest -q"],
                    patch=PATCH_A)
        result = td.compare(data, traj(
            ["ls", "cat src/a.py", "python3 -m pytest -q"], patch=PATCH_A))
        self.assertIsNone(result["first_divergence"])
        self.assertEqual(result["a"]["step_count"], 3)
        self.assertEqual(result["step_delta_b_minus_a"], 0)
        self.assertTrue(result["patch_overlap"]["identical_text"])
        self.assertEqual(result["patch_overlap"]["file_jaccard"], 1.0)

    def test_first_divergence(self):
        result = td.compare(
            traj(["ls", "cat src/a.py", "sed -i 's/1/2/' src/a.py"]),
            traj(["ls", "cat src/b.py", "ls"]),
        )
        div = result["first_divergence"]
        self.assertEqual(div["command_number"], 2)
        self.assertEqual(div["a"]["command"], "cat src/a.py")
        self.assertEqual(div["b"]["command"], "cat src/b.py")
        self.assertEqual(div["a"]["step"], 2)

    def test_prefix_run_diverges_at_end(self):
        result = td.compare(traj(["ls", "cat a.py"]),
                            traj(["ls", "cat a.py", "ls", "ls"]))
        div = result["first_divergence"]
        self.assertEqual(div["command_number"], 3)
        self.assertIsNone(div["a"])
        self.assertEqual(div["b"]["command"], "ls")
        self.assertEqual(result["step_delta_b_minus_a"], 2)
        self.assertEqual(result["command_delta_b_minus_a"], 2)

    def test_whitespace_only_difference_matches(self):
        result = td.compare(traj(["ls   -la"]), traj(["ls -la"]))
        self.assertIsNone(result["first_divergence"])

    def test_task_id_mismatch_warns(self):
        result = td.compare(traj(["ls"], task_id="task-1"),
                            traj(["ls"], task_id="task-2"))
        self.assertTrue(any("task ids differ" in w
                            for w in result["warnings"]))

    def test_exit_status_reported(self):
        result = td.compare(traj(["ls"], exit_status="Submitted"),
                            traj(["ls"], exit_status="LimitsExceeded"))
        self.assertEqual(result["a"]["exit_status"], "Submitted")
        self.assertEqual(result["b"]["exit_status"], "LimitsExceeded")


class TestFilesEdited(unittest.TestCase):
    def test_redirect_sed_tee_touch(self):
        result = td.compare(
            traj(["cat > src/a.py <<'EOF'\nx = 1\nEOF",
                  "sed -i 's/1/2/' src/b.py",
                  "echo hi | tee notes.txt",
                  "touch new_file.py"]),
            traj(["ls"]),
        )
        edited = result["a"]["files_edited"]
        for path in ("src/a.py", "src/b.py", "notes.txt", "new_file.py"):
            self.assertIn(path, edited)
            self.assertEqual(edited[path], ["command"])

    def test_stderr_redirect_and_dev_null_ignored(self):
        result = td.compare(
            traj(["pytest -q 2>err.log", "ls > /dev/null"]), traj(["ls"]))
        self.assertNotIn("err.log", result["a"]["files_edited"])
        self.assertNotIn("/dev/null", result["a"]["files_edited"])

    def test_patch_and_command_basis_merge(self):
        result = td.compare(
            traj(["sed -i 's/1/2/' src/a.py"], patch=PATCH_A),
            traj(["sed -i 's/1/3/' src/c.py"], patch=PATCH_B),
        )
        self.assertEqual(result["a"]["files_edited"]["src/a.py"],
                         ["command", "patch"])
        self.assertEqual(result["a"]["files_edited"]["src/b.py"], ["patch"])
        self.assertEqual(result["files_both"], ["src/a.py"])
        self.assertEqual(result["files_only_a"], ["src/b.py"])
        self.assertEqual(result["files_only_b"], ["src/c.py"])


class TestPatchOverlap(unittest.TestCase):
    def test_overlap_math(self):
        result = td.compare(traj(["ls"], patch=PATCH_A),
                            traj(["ls"], patch=PATCH_B))
        overlap = result["patch_overlap"]
        self.assertTrue(overlap["available"])
        self.assertFalse(overlap["identical_text"])
        self.assertEqual(overlap["files_both"], ["src/a.py"])
        self.assertAlmostEqual(overlap["file_jaccard"], 1 / 3)
        # Added: A {new line, x = 2}, B {new line, y = 3}.
        self.assertEqual(overlap["added_lines_both"], 1)
        self.assertAlmostEqual(overlap["added_line_jaccard"], 1 / 3)
        # Removed: A {old line, x = 1}, B {old line, y = 1}.
        self.assertEqual(overlap["removed_lines_both"], 1)
        self.assertAlmostEqual(overlap["removed_line_jaccard"], 1 / 3)
        self.assertEqual(result["a"]["patch_source"], "info.submission")

    def test_missing_patch_is_unavailable_not_zero(self):
        result = td.compare(traj(["ls"], patch=PATCH_A), traj(["ls"]))
        overlap = result["patch_overlap"]
        self.assertFalse(overlap["available"])
        self.assertEqual(overlap["missing_from"], ["b"])

    def test_patch_key_fallbacks(self):
        data = traj(["ls"])
        data["patch"] = PATCH_A
        summary = td.summarize(data)
        self.assertEqual(summary["patch_source"], "patch")
        self.assertEqual(summary["patch_files"], ["src/a.py", "src/b.py"])

    def test_new_file_patch_dev_null(self):
        patch = ("diff --git a/new.py b/new.py\n"
                 "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+x = 1\n")
        files, added, removed = td.parse_patch(patch)
        self.assertEqual(files, {"new.py"})
        self.assertEqual(added, {"x = 1"})
        self.assertEqual(removed, set())


class TestShapes(unittest.TestCase):
    def test_content_fence_fallback(self):
        data = traj([])
        data["messages"].append({
            "role": "assistant",
            "content": "Plan:\n```bash\nls -la\n```",
        })
        result = td.compare(data, traj(["ls -la"]))
        self.assertIsNone(result["first_divergence"])
        self.assertEqual(result["a"]["commands"][0]["source"],
                         "content_fence")

    def test_bad_shapes_raise(self):
        with self.assertRaises(ValueError):
            td.compare([1], traj(["ls"]))
        with self.assertRaises(ValueError):
            td.compare(traj(["ls"]), {"messages": "nope"})

    def test_result_is_json_serializable(self):
        result = td.compare(traj(["ls"], patch=PATCH_A),
                            traj(["ls"], patch=PATCH_B))
        json.dumps(result)  # raises if private sets leak through


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "traj_diff.py"), *args],
            capture_output=True, text=True, timeout=30,
        )

    def write(self, directory, name, data):
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(data, str):
                handle.write(data)
            else:
                json.dump(data, handle)
        return path

    def test_text_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json",
                           traj(["ls", "cat src/a.py"], patch=PATCH_A))
            b = self.write(tmp, "b.json",
                           traj(["ls", "cat src/b.py"], patch=PATCH_B))
            proc = self.run_cli(a, b)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("First divergent command: #2", proc.stdout)
            self.assertIn("File Jaccard: 0.333", proc.stdout)

    def test_fail_on_divergence_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json", traj(["ls"]))
            b = self.write(tmp, "b.json", traj(["pwd"]))
            self.assertEqual(self.run_cli(a, b).returncode, 0)
            self.assertEqual(
                self.run_cli("--fail-on-divergence", a, b).returncode, 1)
            self.assertEqual(
                self.run_cli("--fail-on-divergence", a, a).returncode, 0)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json", traj(["ls"], patch=PATCH_A))
            b = self.write(tmp, "b.json", traj(["ls"], patch=PATCH_B))
            proc = self.run_cli("--json", a, b)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed["patch_overlap"]["files_both"],
                             ["src/a.py"])

    def test_bad_input_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json", traj(["ls"]))
            bad = self.write(tmp, "bad.json", "{not json")
            self.assertEqual(self.run_cli(a, bad).returncode, 2)
            self.assertEqual(
                self.run_cli(a, os.path.join(tmp, "missing.json")).returncode,
                2)


if __name__ == "__main__":
    unittest.main()
