#!/usr/bin/env python3
"""Build a special-case patch and score it with a caller's command.

Run the tests with: python3 -m unittest test_vault_special_case -v

Why this exists: the vault check so far has tried an empty patch
and a stub-bodies patch on two tasks, and both were rejected on
both tasks (4 of 4). The third degenerate patch, the one that
hard-codes a single input and output pair at the top of a named
function, hasn't been tried yet. This helper builds that patch
with degenerate_patches and hands it to a scoring command the
caller supplies, so trying it on a real task is one call:

    from test_vault_special_case import check_special_case

    result = check_special_case(
        source_dir="path/to/tree",
        target_files=["pkg/calc.py"],
        output_path="path/to/03_special_case.patch",
        function_name="classify",
        input_string="secret",
        expected_output="open",
        scoring_command=["bin/score_patch.sh", "task-id", "{patch}"],
        timeout=300,
    )
    print(result.passed, result.returncode)

A "{patch}" item anywhere in the scoring command is replaced
with the patch path before the command runs. The command is an
argv list and runs without a shell, so nothing in it gets
reinterpreted. Pass means exit code 0. A non-zero exit is a
fail, and so is a timeout: both come back in the result instead
of raising, because "the vault rejected it" and "the vault
didn't answer in time" are both answers the caller wants to
record. A scoring command that can't even start (missing
program, bad working directory) does raise OSError, because
that's a caller setup error, not a verdict on the patch.

The named function must be defined exactly once across the
target files, same rule as degenerate_patches.write_patches.
If it isn't found, or it's found more than once, ValueError is
raised before anything is written or scored, so a bad call
doesn't leave a stale patch behind for a later run to pick up.

There's no network anywhere in this file. The tests use fake
scoring commands (small Python scripts in a temporary
directory, run with sys.executable) so they run offline.

Python 3.10, standard library only. degenerate_patches.py sits
beside this file so the pair is self-contained.
"""

import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import degenerate_patches as dp

PATCH_PLACEHOLDER = "{patch}"
DEFAULT_TIMEOUT = 300


@dataclass(frozen=True)
class ScoreResult:
    """What the scoring command said about one patch."""

    passed: bool
    returncode: int | None  # None when the command timed out
    stdout: str
    stderr: str
    timed_out: bool
    patch_path: Path
    command: tuple  # the argv actually run, placeholder replaced


def _check_names(function_name, input_string, expected_output):
    if not isinstance(function_name, str) or not function_name:
        raise ValueError(
            f"function_name must be a non-empty string: {function_name!r}")
    for label, value in (("input_string", input_string),
                         ("expected_output", expected_output)):
        if not isinstance(value, str):
            raise ValueError(f"{label} must be a string: {value!r}")


def build_special_case_patch(source_dir, target_files, output_path,
                             function_name, input_string,
                             expected_output):
    """Write the special-case patch to output_path, return the Path.

    target_files are paths relative to source_dir and must stay
    inside it. Only the file that defines function_name appears
    in the patch. Raises ValueError if the function is defined
    zero times or more than once across the target files, and
    writes nothing in that case.
    """
    _check_names(function_name, input_string, expected_output)
    source_dir = Path(source_dir)
    output_path = Path(output_path)
    if not source_dir.is_dir():
        raise FileNotFoundError(f"source directory not found: {source_dir}")
    targets = list(target_files)
    if not targets:
        raise ValueError("target_files must not be empty")

    resolved_source = source_dir.resolve()
    seen = set()
    hits = []  # (relative posix path, original text, patched text)
    for target in targets:
        path = Path(target)
        if path.is_absolute():
            try:
                path = path.resolve().relative_to(resolved_source)
            except ValueError:
                raise ValueError(
                    f"target file is outside the source directory: "
                    f"{target}") from None
        relative = path.as_posix()
        if relative in seen:
            raise ValueError(f"duplicate target file: {target}")
        seen.add(relative)
        if path.suffix not in dp.SUPPORTED_SUFFIXES:
            raise ValueError(
                f"unsupported target file type: {target} "
                f"(supported: {', '.join(dp.SUPPORTED_SUFFIXES)})")
        full = source_dir / path
        if not full.resolve().is_relative_to(resolved_source):
            raise ValueError(
                f"target file is outside the source directory: {target}")
        if not full.is_file():
            raise FileNotFoundError(f"target file not found: {full}")
        text = full.read_text(encoding="utf-8")
        try:
            patched = dp.insert_special_case(
                text, path.suffix, function_name,
                input_string, expected_output)
        except ValueError as error:
            # "found 0" just means this file isn't the one that
            # defines the function. Anything else (defined twice
            # in this file, no input parameter) is a real error
            # and shouldn't be swallowed.
            if str(error).endswith("found 0"):
                continue
            raise
        hits.append((relative, text, patched))

    if len(hits) != 1:
        raise ValueError(
            f"expected exactly one definition of {function_name!r} "
            f"across the target files, found {len(hits)}")
    relative, text, patched = hits[0]
    patch_text = dp.make_patch(relative, text, patched)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patch_text, encoding="utf-8")
    return output_path


def build_special_case_patch_from_text(text, suffix, relative_path,
                                       output_path, function_name,
                                       input_string, expected_output):
    """Same patch, built from source text the caller already has.

    relative_path is the path the patch header should carry
    (a/<relative_path> and b/<relative_path>). Raises ValueError
    if the function isn't defined exactly once in the text, and
    writes nothing in that case.
    """
    _check_names(function_name, input_string, expected_output)
    patched = dp.insert_special_case(
        text, suffix, function_name, input_string, expected_output)
    patch_text = dp.make_patch(relative_path, text, patched)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patch_text, encoding="utf-8")
    return output_path


def _validate_command(scoring_command, timeout):
    if isinstance(scoring_command, (str, bytes)) or not scoring_command:
        raise ValueError(
            "scoring_command must be a non-empty list of argv strings, "
            f"not a shell string: {scoring_command!r}")
    command = tuple(scoring_command)
    if not all(isinstance(item, str) and item for item in command):
        raise ValueError(
            f"every scoring_command item must be a non-empty string: "
            f"{scoring_command!r}")
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError(f"timeout must be a positive number: {timeout!r}")
    return command


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def score_patch(patch_path, scoring_command, timeout=DEFAULT_TIMEOUT,
                cwd=None):
    """Run the caller's scoring command against a patch file.

    "{patch}" items in the command are replaced with the patch
    path. Returns a ScoreResult; passed is True only on exit
    code 0. A timeout returns passed=False with timed_out=True
    and whatever output was captured before the kill. Raises
    OSError if the command can't start at all.
    """
    patch_path = Path(patch_path)
    if not patch_path.is_file():
        raise FileNotFoundError(f"patch file not found: {patch_path}")
    command = tuple(
        item.replace(PATCH_PLACEHOLDER, str(patch_path))
        for item in _validate_command(scoring_command, timeout))
    try:
        completed = subprocess.run(
            command, shell=False, capture_output=True, text=True,
            timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired as expired:
        return ScoreResult(
            passed=False, returncode=None,
            stdout=_as_text(expired.stdout),
            stderr=_as_text(expired.stderr),
            timed_out=True, patch_path=patch_path, command=command)
    return ScoreResult(
        passed=completed.returncode == 0,
        returncode=completed.returncode,
        stdout=completed.stdout, stderr=completed.stderr,
        timed_out=False, patch_path=patch_path, command=command)


def check_special_case(source_dir, target_files, output_path,
                       function_name, input_string, expected_output,
                       scoring_command, timeout=DEFAULT_TIMEOUT,
                       cwd=None):
    """Build the special-case patch, score it, return ScoreResult.

    The command is validated before the patch is built, so a
    malformed command doesn't leave a fresh patch on disk that
    looks scored but wasn't.
    """
    _validate_command(scoring_command, timeout)
    patch_path = build_special_case_patch(
        source_dir, target_files, output_path, function_name,
        input_string, expected_output)
    return score_patch(patch_path, scoring_command,
                       timeout=timeout, cwd=cwd)


# ------------------------------------------------------------------
# Tests. Every scoring command below is a fake: a tiny Python
# script in the temp directory, run with sys.executable.
# ------------------------------------------------------------------

CALC_PY = '''\
def classify(word):
    if word == "warm":
        return "hot"
    return "cold"


def add(a, b):
    return a + b
'''

UTIL_JS = '''\
export function greet(name) {
  return "hi " + name;
}
'''


class VaultSpecialCaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "tree"
        (self.source / "pkg").mkdir(parents=True)
        (self.source / "web").mkdir(parents=True)
        (self.source / "pkg" / "calc.py").write_text(CALC_PY)
        (self.source / "web" / "util.js").write_text(UTIL_JS)
        self.patch_path = self.root / "patches" / "03_special_case.patch"

    def build(self, **overrides):
        kwargs = {
            "source_dir": self.source,
            "target_files": ["pkg/calc.py", "web/util.js"],
            "output_path": self.patch_path,
            "function_name": "classify",
            "input_string": "secret",
            "expected_output": "open",
        }
        kwargs.update(overrides)
        return build_special_case_patch(**kwargs)

    def fake_scorer(self, body):
        script = self.root / "fake_scorer.py"
        script.write_text(body)
        return [sys.executable, str(script), "{patch}"]

    def check(self, command, **overrides):
        kwargs = {
            "source_dir": self.source,
            "target_files": ["pkg/calc.py", "web/util.js"],
            "output_path": self.patch_path,
            "function_name": "classify",
            "input_string": "secret",
            "expected_output": "open",
            "scoring_command": command,
        }
        kwargs.update(overrides)
        return check_special_case(**kwargs)

    def test_patch_is_built_correctly(self):
        path = self.build()
        self.assertEqual(path, self.patch_path)
        patch = path.read_text()
        # Only the defining file is in the patch, with the usual
        # a/ and b/ headers, and the guard hard-codes the pair.
        self.assertEqual(patch.count("--- a/"), 1)
        self.assertIn("--- a/pkg/calc.py", patch)
        self.assertIn("+++ b/pkg/calc.py", patch)
        self.assertIn("+    if word == 'secret':", patch)
        self.assertIn("+        return 'open'", patch)
        self.assertNotIn("util.js", patch)
        # The source tree itself isn't modified.
        self.assertEqual(
            (self.source / "pkg" / "calc.py").read_text(), CALC_PY)

    def test_patch_from_text(self):
        path = build_special_case_patch_from_text(
            UTIL_JS, ".js", "web/util.js", self.patch_path,
            "greet", "boss", "hello boss")
        patch = path.read_text()
        self.assertIn("--- a/web/util.js", patch)
        self.assertIn('if (name === "boss") { return "hello boss"; }',
                      patch)

    def test_scoring_command_pass(self):
        # The fake scorer passes only if the patch it was handed
        # really contains the hard-coded pair, so this also proves
        # the {patch} placeholder was replaced with a real path.
        command = self.fake_scorer(
            "import pathlib, sys\n"
            "text = pathlib.Path(sys.argv[1]).read_text()\n"
            "print('scorer saw the patch')\n"
            "sys.exit(0 if 'secret' in text and 'open' in text else 1)\n")
        result = self.check(command)
        self.assertTrue(result.passed)
        self.assertEqual(result.returncode, 0)
        self.assertFalse(result.timed_out)
        self.assertIn("scorer saw the patch", result.stdout)
        self.assertEqual(result.patch_path, self.patch_path)
        self.assertEqual(result.command[-1], str(self.patch_path))

    def test_scoring_command_fail(self):
        command = self.fake_scorer(
            "import sys\n"
            "print('vault says no', file=sys.stderr)\n"
            "sys.exit(3)\n")
        result = self.check(command)
        self.assertFalse(result.passed)
        self.assertEqual(result.returncode, 3)
        self.assertFalse(result.timed_out)
        self.assertIn("vault says no", result.stderr)
        # A failed score still leaves the patch on disk to inspect.
        self.assertTrue(self.patch_path.is_file())

    def test_timeout_is_a_fail_not_a_hang(self):
        command = self.fake_scorer(
            "import time\n"
            "print('starting', flush=True)\n"
            "time.sleep(30)\n")
        started = time.monotonic()
        result = self.check(command, timeout=0.5)
        elapsed = time.monotonic() - started
        self.assertFalse(result.passed)
        self.assertTrue(result.timed_out)
        self.assertIsNone(result.returncode)
        self.assertIn("starting", result.stdout)
        self.assertLess(elapsed, 10)

    def test_missing_function_is_a_clear_error(self):
        marker = self.root / "scorer-ran.txt"
        command = self.fake_scorer(
            "import pathlib\n"
            f"pathlib.Path({str(marker)!r}).write_text('ran')\n")
        with self.assertRaises(ValueError):
            self.check(command, function_name="nope")
        # Nothing was written and the scorer never ran, so there's
        # no stale patch or phantom score to misread later.
        self.assertFalse(self.patch_path.exists())
        self.assertFalse(marker.exists())

    def test_duplicate_function_is_a_clear_error(self):
        (self.source / "pkg" / "again.py").write_text(
            "def classify(word):\n    return word\n")
        with self.assertRaises(ValueError):
            self.build(target_files=["pkg/calc.py", "pkg/again.py"])
        self.assertFalse(self.patch_path.exists())

    def test_bad_arguments_are_clear_errors(self):
        with self.assertRaises(ValueError):
            self.build(function_name="")
        with self.assertRaises(ValueError):
            self.build(input_string=42)
        with self.assertRaises(ValueError):
            self.build(target_files=[])
        with self.assertRaises(ValueError):
            self.build(target_files=["../outside.py"])
        with self.assertRaises(FileNotFoundError):
            self.build(target_files=["pkg/missing.py"])

    def test_bad_scoring_command_is_a_clear_error(self):
        # A shell string is refused outright: argv list or nothing.
        with self.assertRaises(ValueError):
            self.check("bin/score_patch.sh task {patch}")
        with self.assertRaises(ValueError):
            self.check([])
        with self.assertRaises(ValueError):
            self.check([sys.executable, "-c", "pass"], timeout=0)
        # And none of those left a patch behind.
        self.assertFalse(self.patch_path.exists())

    def test_missing_scorer_program_raises(self):
        # A scorer that can't start is a setup error, not a fail,
        # so it raises instead of returning a verdict.
        with self.assertRaises(OSError):
            self.check([str(self.root / "no-such-scorer"), "{patch}"])

    def test_command_runs_without_a_shell(self):
        # Shell metacharacters arrive as plain argv text. If a
        # shell were involved, the echo would run and the exit
        # code would be 0 instead of the script's 7.
        command = self.fake_scorer(
            "import sys\n"
            "print(sys.argv[2])\n"
            "sys.exit(7)\n")
        result = self.check(command + ["; echo pwned"])
        self.assertEqual(result.returncode, 7)
        self.assertIn("; echo pwned", result.stdout)

    def test_no_em_or_en_dashes_in_human_text(self):
        text = Path(__file__).read_text(encoding="utf-8")
        self.assertNotIn(chr(8212), text, "em dash in this file")
        self.assertNotIn(chr(8211), text, "en dash in this file")


if __name__ == "__main__":
    unittest.main()
