"""Tests for command_gate. Run from this directory:

    python3 -I test_command_gate.py
"""

import contextlib
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from command_gate import (  # noqa: E402
    EDIT, EDIT_FORBIDDEN, EXPLORE, READ_EDIT, RUN_TESTS, SUBMIT,
    SUBMIT_TOKEN, UNKNOWN, classify, main,
)

EDIT_FILES = ["src/a.js", "src/b.js"]
TEST_FILES = ["tests/a.test.js"]


def kind(command, edit=EDIT_FILES, test=TEST_FILES, repo_root="."):
    return classify(command, edit, test, repo_root).kind


class MustPassFixtures(unittest.TestCase):
    """The five real exploration commands from the spec."""

    def test_five_exploration_commands(self):
        for command in ("ls -la", "pwd", "find . -type f", "ls -la /",
                        "ls /content"):
            with self.subTest(command=command):
                self.assertEqual(kind(command), EXPLORE)


class ExploreCases(unittest.TestCase):
    CASES = [
        "ls",
        "ls src",
        "ls -R",
        "tree",
        "tree -L 2 src",
        "find src -type f -name '*.js'",
        "cat README.md",
        "cat /etc/hosts",
        "head -n 20 package.json",
        "grep -rn foo .",
        "grep -rn foo src/",
        "grep -r foo",
        "rg foo",
        "cat ~/notes.txt",
        "cd /tmp && cat a.js",
        "cd .. && cat src/a.js",
        "ls && cat src/a.js",          # EXPLORE beats READ_EDIT
        "cat README.md > src/a.js",    # EXPLORE beats EDIT
        "ls > src/a.js",
        "git status",
        "git diff",
        "git log --oneline -5",
        "node --version",
        "echo hello",
        "cat *.md",
        "wc -l README.md",
        "diff src/a.js README.md",
        "cat < README.md",
        "/bin/ls -la",
        "true",
    ]

    def test_explore(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(kind(command), EXPLORE)


class ReadEditCases(unittest.TestCase):
    CASES = [
        "cat src/a.js",
        "cat ./src/./a.js",
        "cat src/../src/a.js",
        "cat tests/a.test.js",
        "sed -n '1,5p' src/a.js",
        "sed -n '10,20p' tests/a.test.js",
        "head -n 20 src/a.js",
        "head -20 src/a.js",
        "tail -5 tests/a.test.js",
        "tail -n +10 src/b.js",
        "grep -n foo src/a.js",
        "grep -rn foo src/a.js tests/a.test.js",
        "grep -n 'a;b' src/a.js",
        "cd src && cat a.js",
        "cd src && cd .. && cat src/a.js",
        "cat src/a.js | grep -n foo",
        "cat src/*.js",
        "wc -l src/a.js",
        "diff src/a.js src/b.js",
        "git diff src/a.js",
        "cat < src/a.js",
        "sort src/a.js",
        "cat src/a.js > /dev/null",
        "cat src/a.js 2>/dev/null",
        "patch --dry-run < fix.patch",
        "git apply --check fix.patch",
    ]

    def test_read_edit(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(kind(command), READ_EDIT)


class EditCases(unittest.TestCase):
    CASES = [
        "sed -i 's/x/y/' src/a.js",
        "sed -i '' 's/x/y/' src/a.js",
        "sed -e 's/x/y/' -i src/a.js",
        "cd src && sed -i 's/x/y/' a.js",
        "echo hello > src/a.js",
        "echo hello >> src/a.js",
        "printf 'x\\n' > src/b.js",
        "cat src/a.js > src/b.js",
        "cat > src/a.js <<'EOF'\nconst x = 1;\nEOF",
        "cat >src/a.js<<EOF\nconst x = 1;\nEOF",
        "cat >> src/a.js <<'EOF'\nmore\nEOF",
        "python3 - <<'PY'\nopen('src/a.js', 'w').write('x')\nPY",
        "python3 <<'PY'\n"
        "data = open('src/a.js').read()\n"
        "open('src/a.js', 'w').write(data.replace('x', 'y'))\n"
        "PY",
        "python3 - <<'PY'\n"
        "from pathlib import Path\n"
        "Path('src/a.js').write_text('x')\n"
        "PY",
        "python3 -c \"open('src/a.js', 'w').write('x')\"",
        "node -e \"require('fs').writeFileSync('src/a.js', 'x')\"",
        "echo hi | tee src/a.js",
        "tee src/a.js < /dev/null",
        "cp src/a.js src/b.js",
        "cp README.md src/a.js",
        "mv src/a.js src/b.js",
        "chmod +x src/a.js",
        "touch src/a.js",
        "dd if=/dev/zero of=src/a.js",
        "sort -o src/b.js src/a.js",
        "patch -p1 < fix.patch",
        "patch src/a.js < fix.patch",
        "git apply fix.patch",
        "apply fix.patch",
        "sed -i 's/x/y/' src/a.js && npm test",   # EDIT beats RUN_TESTS
        "echo " + SUBMIT_TOKEN + " > src/a.js",  # EDIT beats SUBMIT
        "> src/a.js",
    ]

    def test_edit(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(kind(command), EDIT)


class EditForbiddenCases(unittest.TestCase):
    # (command, file that must be named in the reason)
    CASES = [
        ("sed -i 's/x/y/' tests/a.test.js", "tests/a.test.js"),
        ("sed -i 's/x/y/' src/other.js", "src/other.js"),
        ("cat src/a.js > src/other.js", "src/other.js"),
        ("echo hi > notes.txt", "notes.txt"),
        ("echo hi >> tests/a.test.js", "tests/a.test.js"),
        ("cat > tests/a.test.js <<'EOF'\nx\nEOF", "tests/a.test.js"),
        ("cat > /tmp/x.js <<'EOF'\nx\nEOF", "/tmp/x.js"),
        ("python3 - <<'PY'\nopen('tests/a.test.js', 'w')\nPY",
         "tests/a.test.js"),
        ("python3 -c \"open('out.txt', 'w')\"", "out.txt"),
        ("node -e \"require('fs').writeFileSync('out.txt', 'x')\"",
         "out.txt"),
        ("echo hi | tee tests/a.test.js", "tests/a.test.js"),
        ("cp src/a.js tests/a.test.js", "tests/a.test.js"),
        ("mv src/a.js notes.txt", "notes.txt"),
        ("mv tmp.js src/a.js", "tmp.js"),
        ("rm src/a.js", "src/a.js"),
        ("rm -rf /", "/"),
        ("cat src/a.js; rm tests/a.test.js", "tests/a.test.js"),
        ("chmod +x run.sh", "run.sh"),
        ("touch newfile.txt", "newfile.txt"),
        ("mkdir -p src/newdir", "src/newdir"),
        ("ln -s src/a.js link.js", "link.js"),
        ("sed -i.bak 's/x/y/' src/a.js", "src/a.js.bak"),
        ("sed 's/x/y/w out.txt' src/a.js", "out.txt"),
        ("sed -i 's/x/y/' src/*.js", "src/*.js"),
        ("find . -name '*.js' -delete", "."),
        ("npm test > test.log", "test.log"),
        ("ls 2> errors.log", "errors.log"),
        ("sort -o out.txt src/a.js", "out.txt"),
        ("patch notes.txt < fix.patch", "notes.txt"),
        ("> notes.txt", "notes.txt"),
        ("echo " + SUBMIT_TOKEN + " > notes.txt", "notes.txt"),
        ("cd src && echo hi > other.js", "src/other.js"),
        ("dd if=/dev/zero of=/dev/sda", "/dev/sda"),
    ]

    def test_forbidden_and_reason_names_file(self):
        for command, named in self.CASES:
            with self.subTest(command=command):
                result = classify(command, EDIT_FILES, TEST_FILES)
                self.assertEqual(result.kind, EDIT_FORBIDDEN)
                self.assertIn(named, result.reason)


class RunTestsCases(unittest.TestCase):
    CASES = [
        "npm test",
        "npm run test",
        "npm test -- --watch=false",
        "yarn test",
        "pnpm test",
        "node --test",
        "node --test tests/",
        "pytest",
        "pytest -q tests/",
        "python3 -m unittest",
        "python -m unittest discover",
        "python3 -m pytest -q",
        "npx vitest",
        "npx vitest run",
        "npx jest",
        "vitest run",
        "jest src/a.js",
        "./node_modules/.bin/jest",
        "npm test 2>&1 | tail -20",
        "cd src && npm test",
    ]

    def test_run_tests(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(kind(command), RUN_TESTS)


class SubmitCases(unittest.TestCase):
    def test_submit(self):
        for command in (
                "echo " + SUBMIT_TOKEN,
                "echo '" + SUBMIT_TOKEN + "'",
                'echo "' + SUBMIT_TOKEN + '"',
                "echo -n " + SUBMIT_TOKEN,
                "echo done " + SUBMIT_TOKEN,
        ):
            with self.subTest(command=command):
                self.assertEqual(kind(command), SUBMIT)

    def test_token_elsewhere_is_not_submit(self):
        self.assertEqual(kind("grep " + SUBMIT_TOKEN + " src/a.js"),
                         READ_EDIT)
        self.assertEqual(kind("printf " + SUBMIT_TOKEN), UNKNOWN)
        # EXPLORE beats SUBMIT under the strictest-wins rule.
        self.assertEqual(
            kind("echo done && echo " + SUBMIT_TOKEN), EXPLORE)
        # A forbidden write beats the submit token.
        self.assertEqual(
            kind("echo " + SUBMIT_TOKEN + "; rm notes.txt"),
            EDIT_FORBIDDEN)


class UnknownCases(unittest.TestCase):
    CASES = [
        "",
        "   ",
        "cat",
        "grep foo",
        "unknowncmd --help",
        "curl https://example.com",
        "wget https://example.com/x.js -O src/a.js",
        "ssh host cat src/a.js",
        "bash -c 'cat src/a.js'",
        "sh -c 'ls'",
        "xargs rm < list.txt",
        "env FOO=1 npm test",
        "FOO=bar cat src/a.js",
        "sudo cat src/a.js",
        "cat $(ls)",
        "cat `ls`",
        "cat $HOME/.bashrc",
        "(cat src/a.js)",
        "cat src/{a,b}.js",
        "cd - && cat src/a.js",
        "node src/a.js",
        "python3 src/a.js",
        "node -e \"console.log(1)\"",
        "python3 -c \"import os; os.remove('src/a.js')\"",
        "python3 - <<'PY'\nimport subprocess\nPY",
        "python3 - <<'PY'\nname = 'src/a.js'\nopen(name, 'w')\nPY",
        "awk '{print}' src/a.js",
        "perl -pi -e 's/x/y/' src/a.js",
        "npm install lodash",
        "npm run build",
        "npx cowsay hi",
        "pytest --junitxml=out.xml",
        "git checkout -- src/a.js",
        "git commit -m x",
        "git push",
        "find . -exec cat {} \\;",
        "sed -f script.sed src/a.js",
        "tar -xf bundle.tar",
        "make test",
        "vi src/a.js",
        "./run.sh",
        "/tmp/ls",
        "cat 'src/a.js",                     # unbalanced quote
        "cat > src/a.js <<EOF\nnever closed",
        "cat > src/a.js <<EOF\n$HOME\nEOF",  # unquoted heredoc expansion
        "ls --frobnicate",
        "grep --frobnicate foo src/a.js",
        "tee src/a.js",       # no input source, would read the terminal
        "patch -p1",
        "patch src/a.js",
        "git apply",
        "dd of=src/a.js",
        "cat > src/a.js",
    ]

    def test_unknown(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(kind(command), UNKNOWN)


class CompoundAndQuoting(unittest.TestCase):
    def test_quoted_separators_are_literal(self):
        self.assertEqual(kind("grep -n 'a && b' src/a.js"), READ_EDIT)
        self.assertEqual(kind("echo 'x; rm -rf /' > src/a.js"), EDIT)
        # One quoted filename that happens to contain a separator.
        self.assertEqual(kind("cat 'src/a.js; rm -rf /'"), EXPLORE)

    def test_strictest_wins(self):
        self.assertEqual(kind("cat src/a.js && frobnicate"), UNKNOWN)
        self.assertEqual(kind("ls && frobnicate"), UNKNOWN)
        self.assertEqual(kind("frobnicate; rm notes.txt"), EDIT_FORBIDDEN)
        self.assertEqual(kind("cat src/a.js || ls"), EXPLORE)

    def test_pipeline_cwd_does_not_persist(self):
        # In a real shell the cat runs in the original directory.
        self.assertEqual(kind("cd src | cat a.js"), EXPLORE)
        self.assertEqual(kind("cd src && cat a.js"), READ_EDIT)

    def test_background_and_newline_separators(self):
        self.assertEqual(kind("cat src/a.js & ls"), EXPLORE)
        self.assertEqual(kind("cat src/a.js\nls"), EXPLORE)
        self.assertEqual(kind("cat src/a.js\ncat src/b.js"), READ_EDIT)


class PathResolution(unittest.TestCase):
    def test_absolute_inside_repo_with_repo_root(self):
        self.assertEqual(
            kind("cat /repo/src/a.js", repo_root="/repo"), READ_EDIT)
        self.assertEqual(
            kind("cd /repo/src && cat a.js", repo_root="/repo"), READ_EDIT)
        self.assertEqual(
            kind("sed -i 's/x/y/' /repo/tests/a.test.js",
                 repo_root="/repo"),
            EDIT_FORBIDDEN)

    def test_absolute_outside_repo(self):
        self.assertEqual(
            kind("cat /repo2/src/a.js", repo_root="/repo"), EXPLORE)
        self.assertEqual(kind("cat /etc/passwd", repo_root="/repo"),
                         EXPLORE)
        # Without a repo root, absolute paths are outside the repo.
        self.assertEqual(kind("cat /repo/src/a.js"), EXPLORE)

    def test_listed_absolute_edit_file(self):
        self.assertEqual(
            kind("cat /repo/src/a.js", edit=["/repo/src/a.js"]), READ_EDIT)

    def test_file_on_both_lists_is_test_for_writing(self):
        both = ["src/a.js"]
        self.assertEqual(kind("cat src/a.js", edit=both, test=both),
                         READ_EDIT)
        self.assertEqual(
            kind("sed -i 's/x/y/' src/a.js", edit=both, test=both),
            EDIT_FORBIDDEN)

    def test_no_edit_files(self):
        self.assertEqual(kind("echo hi > src/a.js", edit=[], test=[]),
                         EDIT_FORBIDDEN)
        self.assertEqual(kind("cat src/a.js", edit=[], test=[]), EXPLORE)


class ApiShape(unittest.TestCase):
    def test_unpack_and_allowed(self):
        result = classify("cat src/a.js", EDIT_FILES, TEST_FILES)
        cls, reason = result
        self.assertEqual(cls, READ_EDIT)
        self.assertTrue(reason)
        self.assertTrue(result.allowed)
        self.assertEqual(result.cls, READ_EDIT)
        self.assertTrue(str(result).startswith("READ_EDIT: "))

    def test_allowed_flags(self):
        self.assertFalse(classify("ls", EDIT_FILES, TEST_FILES).allowed)
        self.assertFalse(
            classify("rm x", EDIT_FILES, TEST_FILES).allowed)
        self.assertFalse(
            classify("frobnicate", EDIT_FILES, TEST_FILES).allowed)
        self.assertTrue(
            classify("npm test", EDIT_FILES, TEST_FILES).allowed)
        self.assertTrue(
            classify("echo " + SUBMIT_TOKEN, EDIT_FILES,
                     TEST_FILES).allowed)

    def test_bad_command_type(self):
        with self.assertRaises(TypeError):
            classify(None, EDIT_FILES, TEST_FILES)


class Cli(unittest.TestCase):
    def run_cli(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue().strip()

    def test_exit_codes_and_output(self):
        base = ["--edit", "src/a.js", "--test", "tests/a.test.js"]
        code, out = self.run_cli(base + ["--", "cat src/a.js"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("READ_EDIT: "))
        code, out = self.run_cli(base + ["--", "ls -la"])
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("EXPLORE: "))
        code, out = self.run_cli(base + ["--", "rm notes.txt"])
        self.assertEqual(code, 3)
        self.assertTrue(out.startswith("EDIT_FORBIDDEN: "))
        code, out = self.run_cli(base + ["--", "frobnicate"])
        self.assertEqual(code, 4)
        self.assertTrue(out.startswith("UNKNOWN: "))

    def test_command_option_and_json(self):
        code, out = self.run_cli(
            ["--edit", "src/a.js", "--json", "--command", "npm test"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["class"], RUN_TESTS)
        self.assertTrue(payload["allowed"])
        self.assertTrue(payload["reason"])

    def test_repo_root_option(self):
        code, out = self.run_cli(
            ["--edit", "src/a.js", "--repo-root", "/repo",
             "--", "cat /repo/src/a.js"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("READ_EDIT: "))

    def test_usage_error_exit_64(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main([])
        self.assertEqual(caught.exception.code, 64)


if __name__ == "__main__":
    unittest.main()
