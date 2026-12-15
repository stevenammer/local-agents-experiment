"""Tests for trajectory_digest.py. Run: python3 -m unittest.

Fixtures are invented trajectory shapes (T1..Tn style, no
real task text). The shape assumptions are the ones stated
in the tool's docstring; real trajectories are NOT OPENED.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import trajectory_digest as tool


def assistant(command=None, content="thinking"):
    message = {"role": "assistant", "content": content}
    if command is not None:
        message["extra"] = {"actions": [{"command": command}]}
    return message


def observation(text):
    return {"role": "user", "content": text}


def trajectory(messages, info=None):
    data = {"messages": [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "TASK TEXT MUST NOT PRINT"},
    ] + messages}
    if info is not None:
        data["info"] = info
    return data


class DigestShapeTests(unittest.TestCase):
    def test_exactly_ten_lines(self):
        lines = tool.digest("run.traj.json", trajectory([
            assistant("ls"), observation("a.py"),
        ]))
        self.assertEqual(len(lines), 10)

    def test_no_task_text_anywhere(self):
        lines = tool.digest("run.traj.json", trajectory([
            assistant("ls"), observation("x" * 5000),
        ]))
        self.assertNotIn("TASK TEXT", "\n".join(lines))

    def test_counts_and_status(self):
        data = trajectory([
            assistant("ls"), observation("a.py"),
            assistant("cat a.py"), observation("x = 1"),
            assistant("ls"), observation("a.py"),
        ], info={"exit_status": "Submitted", "patch": "diff!"})
        lines = tool.digest("run.traj.json", data)
        self.assertIn("steps: 3", lines)
        self.assertIn("commands: 3", lines)
        self.assertIn(
            "repeat commands: 1 distinct repeated, 1 extra runs",
            lines)
        self.assertIn("most repeated: ls x2", lines)
        self.assertIn("exit status: Submitted", lines)
        self.assertIn("patch bytes: 5", lines)

    def test_empty_patch_is_zero_not_unknown(self):
        data = trajectory([assistant("ls")],
                          info={"exit_status": "Submitted",
                                "patch": ""})
        self.assertIn("patch bytes: 0",
                      tool.digest("r.json", data))

    def test_missing_fields_read_unknown(self):
        lines = tool.digest("r.json", trajectory([assistant("ls")]))
        self.assertIn("exit status: unknown", lines)
        self.assertIn("patch bytes: unknown", lines)
        self.assertIn("first-edit step: none detected", lines)
        self.assertIn("most repeated: none", lines)

    def test_task_message_is_not_the_longest_observation(self):
        data = trajectory([
            assistant("ls"), observation("short"),
        ])
        data["messages"][1]["content"] = "T" * 9999
        lines = tool.digest("r.json", data)
        longest = [l for l in lines
                   if l.startswith("longest observation")][0]
        self.assertIn("5 chars", longest)

    def test_longest_observation_index(self):
        data = trajectory([
            assistant("ls"), observation("ab"),
            assistant("ls"), observation("abcd"),
        ])
        lines = tool.digest("r.json", data)
        # messages: system, task, a, obs, a, obs -> index 5.
        self.assertIn("longest observation: 4 chars at message 5",
                      lines)


class FirstEditTests(unittest.TestCase):
    def first_edit(self, commands):
        messages = []
        for command in commands:
            messages += [assistant(command), observation("ok")]
        lines = tool.digest("r.json", trajectory(messages))
        return [l for l in lines
                if l.startswith("first-edit")][0]

    def test_sed_in_place(self):
        self.assertEqual(
            self.first_edit(["ls", "sed -i 's/a/b/' x.py"]),
            "first-edit step: 2")

    def test_redirect_to_file(self):
        self.assertEqual(
            self.first_edit(["cat > x.py <<'EOF'\ny\nEOF"]),
            "first-edit step: 1")

    def test_redirect_to_dev_null_is_not_an_edit(self):
        self.assertEqual(
            self.first_edit(["pytest -q > /dev/null 2>&1"]),
            "first-edit step: none detected")

    def test_git_apply_and_tee(self):
        self.assertEqual(self.first_edit(["git apply fix.patch"]),
                         "first-edit step: 1")
        self.assertEqual(
            self.first_edit(["ls", "echo x | tee x.py"]),
            "first-edit step: 2")

    def test_reading_is_not_editing(self):
        self.assertEqual(
            self.first_edit(["cat x.py", "grep -n foo x.py"]),
            "first-edit step: none detected")


class TruncationTests(unittest.TestCase):
    def test_exactly_80_chars_not_truncated(self):
        shown, cut = tool.truncate("x" * 80)
        self.assertEqual((len(shown), cut), (80, False))

    def test_81_chars_truncated_with_marker(self):
        shown, cut = tool.truncate("x" * 81)
        self.assertTrue(cut)
        self.assertEqual(len(shown), 80)
        self.assertTrue(shown.endswith("..."))

    def test_long_repeat_shown_truncated_and_counted(self):
        long_command = "echo " + "y" * 200
        data = trajectory([
            assistant(long_command), observation("ok"),
            assistant(long_command), observation("ok"),
        ])
        lines = tool.digest("r.json", data)
        most = [l for l in lines
                if l.startswith("most repeated")][0]
        self.assertLessEqual(len(most.split(": ", 1)[1]), 84)
        self.assertIn("...", most)
        self.assertIn("commands truncated for display: 2", lines)

    def test_no_line_shows_a_command_over_80_chars(self):
        long_command = "echo " + "y" * 500
        data = trajectory([
            assistant(long_command), observation("ok"),
            assistant(long_command), observation("ok"),
        ])
        for line in tool.digest("r.json", data):
            self.assertNotIn("y" * 81, line)


class ShapeVariantTests(unittest.TestCase):
    def test_bare_list(self):
        lines = tool.digest("r.json", [assistant("ls")])
        self.assertIn("steps: 1", lines)

    def test_tool_calls_arguments_json_string(self):
        message = {"role": "assistant", "content": "",
                   "tool_calls": [{"function": {
                       "arguments": json.dumps(
                           {"command": "sed -i 's/a/b/' x.py"})}}]}
        lines = tool.digest("r.json", trajectory([message]))
        self.assertIn("commands: 1", lines)
        self.assertIn("first-edit step: 1", lines)

    def test_fenced_bash_block(self):
        message = assistant(
            content="plan\n```bash\nls -la\n```\ndone")
        lines = tool.digest("r.json", trajectory([message]))
        self.assertIn("commands: 1", lines)

    def test_no_messages_list_raises(self):
        with self.assertRaises(ValueError):
            tool.digest("r.json", {"nope": []})


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(argv)
        return code, out.getvalue()

    def test_two_files_twenty_lines(self):
        paths = []
        for name in ("a.traj.json", "b.traj.json"):
            path = self.dir / name
            path.write_text(json.dumps(
                trajectory([assistant("ls")])))
            paths.append(str(path))
        code, out = self.run_main(paths)
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 20)

    def test_bad_json_exit_2(self):
        path = self.dir / "bad.json"
        path.write_text("not json")
        code, _ = self.run_main([str(path)])
        self.assertEqual(code, 2)

    def test_missing_file_exit_2(self):
        code, _ = self.run_main([str(self.dir / "nope.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
