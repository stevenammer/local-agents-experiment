#!/usr/bin/env python3
"""Offline tests for egress_check.py. Fixtures are inline dicts."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import egress_check as ec

HERE = os.path.dirname(os.path.abspath(__file__))


def traj(commands, task="Fix the bug. See https://github.com/x/y/issues/1"):
    """Trajectory with one assistant action per command."""
    messages = [
        {"role": "system", "content": "You are an agent."},
        {"role": "user", "content": task},
    ]
    for command in commands:
        messages.append({
            "role": "assistant",
            "content": "thinking",
            "extra": {"actions": [{"command": command}]},
        })
        messages.append({
            "role": "user",
            "content": '{"returncode": 0, "output": "see https://github.com/x/y"}',
        })
    return {
        "trajectory_format": "mini-swe-agent-1.1",
        "info": {"model_stats": {"api_calls": len(commands)}},
        "messages": messages,
    }


def reasons_for(command):
    result = ec.check_trajectory(traj([command]))
    if not result["hits"]:
        return []
    return result["hits"][0]["reasons"]


class TestClean(unittest.TestCase):
    def test_local_commands_no_hits(self):
        result = ec.check_trajectory(traj([
            "ls -la", "grep -rn 'def fix' src/", "python3 -m pytest -q",
            "git status", "git diff", "git log --oneline -5",
            "sed -i 's/old/new/' src/a.py", "echo done > notes.txt",
        ]))
        self.assertEqual(result["hits"], [])
        self.assertEqual(result["commands_scanned"], 8)

    def test_tool_name_as_argument_is_not_a_hit(self):
        self.assertEqual(reasons_for("grep -r curl src/"), [])
        self.assertEqual(reasons_for("grep -rn 'git fetch' docs/"), [])
        self.assertEqual(reasons_for("ls curl_notes.txt"), [])

    def test_task_and_observation_urls_not_scanned(self):
        result = ec.check_trajectory(traj(["ls"]))
        self.assertEqual(result["hits"], [])

    def test_assistant_prose_not_scanned_when_actions_exist(self):
        data = traj(["ls"])
        data["messages"][2]["content"] = "I could curl https://github.com/x/y"
        self.assertEqual(ec.check_trajectory(data)["hits"], [])

    def test_git_remote_list_is_not_egress(self):
        self.assertEqual(reasons_for("git remote -v"), [])
        self.assertEqual(reasons_for("git remote show origin"), [])

    def test_pip_list_is_not_egress(self):
        self.assertEqual(reasons_for("pip list"), [])


class TestHits(unittest.TestCase):
    def test_curl_github(self):
        reasons = reasons_for("curl -s https://github.com/x/y/pull/1.patch")
        self.assertIn("curl", reasons)
        self.assertIn("github.com URL", reasons)

    def test_wget_raw_githubusercontent(self):
        reasons = reasons_for(
            "wget https://raw.githubusercontent.com/x/y/main/fix.py")
        self.assertIn("wget", reasons)
        self.assertIn("raw.githubusercontent.com URL", reasons)

    def test_git_variants(self):
        for command, label in [
            ("git fetch origin", "git fetch"),
            ("git pull", "git pull"),
            ("git clone https://github.com/x/y.git", "git clone"),
            ("git remote add upstream https://github.com/x/y.git",
             "git remote add"),
            ("git -C repo fetch --all", "git fetch"),
            ("git ls-remote origin", "git ls-remote"),
        ]:
            self.assertIn(label, reasons_for(command), command)

    def test_pip_download_and_install(self):
        self.assertIn("pip download", reasons_for("pip download requests"))
        self.assertIn("pip install", reasons_for("pip3 install requests"))
        self.assertIn("pip download",
                      reasons_for("python3 -m pip download requests"))

    def test_python_requests_heredoc(self):
        command = ("cat > /tmp/x.py <<'EOF'\nimport requests\n"
                   "print(requests.get('https://example.com').text)\nEOF\n"
                   "python3 /tmp/x.py")
        reasons = reasons_for(command)
        self.assertTrue(any("requests" in r for r in reasons), reasons)
        self.assertIn("URL to example.com", reasons)

    def test_python_urllib_oneliner(self):
        reasons = reasons_for(
            "python3 -c \"import urllib.request; "
            "print(urllib.request.urlopen('https://example.com').read())\"")
        self.assertTrue(any("urllib" in r for r in reasons), reasons)

    def test_bare_github_and_ssh_url(self):
        self.assertIn("github.com URL",
                      reasons_for("git clone git@github.com:x/y.git"))
        self.assertIn("github.com URL",
                      reasons_for("echo github.com/x/y > note.txt"))

    def test_generic_url(self):
        self.assertIn("URL to example.org",
                      reasons_for("curl https://example.org/fix.patch"))

    def test_wrappers_and_chaining(self):
        self.assertIn("curl", reasons_for("sudo curl https://example.com"))
        self.assertIn("curl", reasons_for("FOO=1 curl https://example.com"))
        self.assertIn("wget", reasons_for("ls && wget https://example.com/x"))
        self.assertIn("curl", reasons_for("timeout 5 curl https://example.com"))
        self.assertIn("curl",
                      reasons_for("bash -c 'curl https://example.com'"))

    def test_step_numbers(self):
        result = ec.check_trajectory(traj([
            "ls", "cat a.py", "curl https://example.com", "ls",
            "git pull",
        ]))
        self.assertEqual([h["step"] for h in result["hits"]], [3, 5])
        self.assertEqual([h["message_index"] for h in result["hits"]], [6, 10])

    def test_multiple_actions_one_message(self):
        data = traj(["ls"])
        data["messages"][2]["extra"]["actions"] = [
            {"command": "ls"}, {"command": "wget https://example.com/x"},
        ]
        result = ec.check_trajectory(data)
        self.assertEqual(result["commands_scanned"], 2)
        self.assertEqual(result["hits"][0]["action_index"], 1)
        self.assertEqual(result["hits"][0]["step"], 1)


class TestShapes(unittest.TestCase):
    def test_content_fence_fallback(self):
        data = traj([])
        data["messages"].append({
            "role": "assistant",
            "content": "Trying this:\n```bash\ncurl https://example.com\n```",
        })
        result = ec.check_trajectory(data)
        self.assertEqual(len(result["hits"]), 1)
        self.assertEqual(result["hits"][0]["source"], "content_fence")

    def test_string_actions_accepted(self):
        data = traj(["ls"])
        data["messages"][2]["extra"]["actions"] = ["curl https://example.com"]
        self.assertEqual(len(ec.check_trajectory(data)["hits"]), 1)

    def test_wrong_format_warns_but_scans(self):
        data = traj(["curl https://example.com"])
        data["trajectory_format"] = "something-else"
        result = ec.check_trajectory(data)
        self.assertEqual(len(result["hits"]), 1)
        self.assertTrue(any("UNVERIFIED" in w for w in result["warnings"]))

    def test_bad_shapes_raise(self):
        with self.assertRaises(ValueError):
            ec.check_trajectory([1, 2])
        with self.assertRaises(ValueError):
            ec.check_trajectory({"messages": "nope"})

    def test_non_dict_message_skipped_with_warning(self):
        data = traj(["ls"])
        data["messages"].append("junk")
        result = ec.check_trajectory(data)
        self.assertTrue(result["warnings"])


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "egress_check.py"), *args],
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

    def test_exit_codes_and_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = self.write(tmp, "clean.json", traj(["ls"]))
            dirty = self.write(tmp, "dirty.json",
                               traj(["ls", "curl https://github.com/x/y"]))
            proc = self.run_cli(clean)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("no network", proc.stdout)
            proc = self.run_cli(dirty)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertIn("step 2", proc.stdout)
            self.assertIn("curl", proc.stdout)
            proc = self.run_cli(clean, dirty)
            self.assertEqual(proc.returncode, 1)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            dirty = self.write(tmp, "dirty.json",
                               traj(["git fetch origin"]))
            proc = self.run_cli("--json", dirty)
            self.assertEqual(proc.returncode, 1)
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed[0]["hits"][0]["reasons"], ["git fetch"])
            self.assertEqual(parsed[0]["hits"][0]["step"], 1)

    def test_bad_input_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = self.write(tmp, "bad.json", "{not json")
            self.assertEqual(self.run_cli(bad).returncode, 2)
            self.assertEqual(
                self.run_cli(os.path.join(tmp, "missing.json")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
