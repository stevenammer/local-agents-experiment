"""Tests for context_pack, using made-up repos in temp folders.

Nothing here touches the network or a real repo. Each test builds the
smallest fake repo that proves its point, because a giant fixture
wouldn't tell us which part broke when something fails.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import context_pack


def write(root, rel, content):
    """Write text (or bytes) to root/rel, making folders as needed."""
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(path, mode) as handle:
        handle.write(content)
    return path


SPEC_JS = """Fix the adding helper so it doesn't drop the second number.

Tests that fail now and must pass:
- adds two numbers
- handles a missing value gracefully

Edit only these files: src/adder.js, src/helper.js.
"""


def make_js_repo(root):
    """Build a fake JS repo. The second listed test isn't in it."""
    write(root, "package.json", '{"name": "fake-adder"}\n')
    write(
        root,
        "src/adder.js",
        "function add(a, b) {\n  return a;\n}\nmodule.exports = add;\n",
    )
    write(root, "src/helper.js", "function twice(n) {\n  return n * 2;\n}\n")
    write(root, "src/deep/nested.js", "const buried = true;\n")
    write(
        root,
        "tests/adder.test.js",
        "const add = require('../src/adder');\n"
        "\n"
        "test('adds two numbers', () => {\n"
        "  expect(add(2, 3)).toBe(5);\n"
        "});\n",
    )
    write(root, "node_modules/junk/index.js", "junk\n")
    write(root, ".git/config", "junk\n")
    write(root, "dist/bundle.js", "junk\n")


def make_python_repo(root):
    """Build a fake Python repo with one failing test name in it."""
    write(root, "calc.py", "def subtract(a, b):\n    return a + b\n")
    write(
        root,
        "tests/test_calc.py",
        "from calc import subtract\n"
        "\n"
        "\n"
        "def test_subtracts_smaller_from_larger():\n"
        "    assert subtract(5, 3) == 2\n",
    )
    return (
        "Fix the subtraction helper.\n\n"
        "Tests that fail now and must pass:\n"
        "- test_subtracts_smaller_from_larger\n\n"
        "Edit only these files: calc.py.\n"
    )


class ContextPackTests(unittest.TestCase):
    def test_js_repo_pack_has_tree_edit_files_and_test_location(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            pack = context_pack.build_pack(repo, SPEC_JS)
            # Tree shows depth 2 but doesn't leak junk folders, and the
            # buried file at depth 3 isn't listed in the tree.
            self.assertIn("src/", pack)
            self.assertIn("adder.js", pack)
            self.assertNotIn("node_modules", pack)
            self.assertNotIn(".git", pack)
            self.assertNotIn("dist/", pack)
            tree = pack.split("## Files to edit")[0]
            self.assertNotIn("nested.js", tree)
            # Edit files appear with line numbers.
            self.assertIn("### `src/adder.js`", pack)
            self.assertIn("2:   return a;", pack)
            self.assertIn("### `src/helper.js`", pack)
            # The found test names its file and line, with context.
            self.assertIn("Found in `tests/adder.test.js` at line 3", pack)
            self.assertIn("expect(add(2, 3)).toBe(5);", pack)

    def test_python_repo_pack(self):
        with tempfile.TemporaryDirectory() as repo:
            spec = make_python_repo(repo)
            pack = context_pack.build_pack(repo, spec)
            self.assertIn("### `calc.py`", pack)
            self.assertIn("2:     return a + b", pack)
            self.assertIn(
                "Found in `tests/test_calc.py` at line 4", pack
            )
            self.assertIn("assert subtract(5, 3) == 2", pack)

    def test_missing_test_name_reports_not_found(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            pack = context_pack.build_pack(repo, SPEC_JS)
            self.assertIn(
                "NOT FOUND: `handles a missing value gracefully`", pack
            )

    def test_missing_edit_file_is_a_clear_line_not_a_crash(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            spec = SPEC_JS.replace(
                "src/helper.js", "src/does_not_exist.js"
            )
            pack = context_pack.build_pack(repo, spec)
            self.assertIn(
                "MISSING: `src/does_not_exist.js` does not exist", pack
            )
            # The rest of the pack still shows up.
            self.assertIn("Found in `tests/adder.test.js`", pack)

    def test_cap_cuts_largest_file_first_and_keeps_test_locations(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            big = "".join(
                "const filler%d = 'aaaaaaaaaaaaaaaaaaaaaaaa';\n" % i
                for i in range(200)
            )
            write(repo, "src/adder.js", big)
            pack = context_pack.build_pack(repo, SPEC_JS, max_chars=3000)
            self.assertLessEqual(len(pack), 3000)
            # The big file went first, the small one stayed, and the
            # pack says what it cut.
            self.assertNotIn("filler199", pack)
            self.assertIn("function twice(n)", pack)
            self.assertIn("Cut `src/adder.js`", pack)
            # Test locations aren't cut, found or not.
            self.assertIn("Found in `tests/adder.test.js` at line 3", pack)
            self.assertIn("NOT FOUND: `handles a missing value", pack)

    def test_binary_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            # A binary edit file, plus a binary test file that happens
            # to contain a listed name. Neither should be read as text.
            write(repo, "src/logo.bin", b"\x89PNG\x00\x01\x02binary")
            write(
                repo,
                "tests/blob.test.js",
                b"\x00\x01 handles a missing value gracefully \x00",
            )
            spec = SPEC_JS.replace("src/helper.js", "src/logo.bin")
            pack = context_pack.build_pack(repo, spec)
            self.assertIn("SKIPPED: `src/logo.bin` is binary", pack)
            self.assertNotIn("PNG", pack)
            self.assertIn(
                "NOT FOUND: `handles a missing value gracefully`", pack
            )

    def test_parse_spec(self):
        edit_files, test_names = context_pack.parse_spec(SPEC_JS)
        self.assertEqual(edit_files, ["src/adder.js", "src/helper.js"])
        self.assertEqual(
            test_names,
            ["adds two numbers", "handles a missing value gracefully"],
        )

    def test_cli_writes_pack_under_the_cap(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            spec_path = write(repo, "spec.txt", SPEC_JS)
            out_path = os.path.join(repo, "pack.md")
            code = context_pack.main(
                [repo, spec_path, "--out", out_path, "--max-chars", "4000"]
            )
            self.assertEqual(code, 0)
            with open(out_path) as handle:
                pack = handle.read()
            self.assertLessEqual(len(pack), 4000)
            self.assertIn("# Context pack", pack)



class SameLineSentenceTest(unittest.TestCase):
    def test_edit_list_stops_at_sentence_break(self):
        files, _ = context_pack.parse_spec(
            "Edit only these files: src/a.js, lib/b.mjs. Do not edit tests or other files.\n")
        self.assertEqual(files, ["src/a.js", "lib/b.mjs"])

if __name__ == "__main__":
    unittest.main()
