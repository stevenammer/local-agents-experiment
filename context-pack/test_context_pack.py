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


def filler_js(count, start=0):
    return "".join(
        "const filler%04d = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';\n" % i
        for i in range(start, start + count)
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

    def test_cap_shrinks_largest_edit_file_instead_of_dropping_it(self):
        with tempfile.TemporaryDirectory() as repo:
            make_js_repo(repo)
            big = "".join(
                "const filler%d = 'aaaaaaaaaaaaaaaaaaaaaaaa';\n" % i
                for i in range(200)
            )
            write(repo, "src/adder.js", big)
            pack = context_pack.build_pack(repo, SPEC_JS, max_chars=3000)
            self.assertLessEqual(len(pack), 3000)
            # The big edit file is shrunk, not cut whole: its heading
            # and big-file note stay, the small edit file stays whole,
            # and the far end of the big file is left out.
            self.assertIn("### `src/adder.js`", pack)
            self.assertIn("Big-file mode", pack)
            self.assertNotIn("Cut `src/adder.js`", pack)
            self.assertNotIn("filler199", pack)
            self.assertIn("function twice(n)", pack)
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

    def test_parse_spec_edit_list_ends_at_first_period_space(self):
        # The real edit line keeps going after the file list. The
        # list ends at the first ". ", so the sentence after it
        # isn't read as a file name.
        edit_files, _names = context_pack.parse_spec(
            "Edit only these files: src/a.js. "
            "Do not edit tests or other files.\n"
        )
        self.assertEqual(edit_files, ["src/a.js"])
        edit_files, _names = context_pack.parse_spec(
            "Edit only these files: src/a.js, src/b.py. "
            "Do not edit tests or other files.\n"
        )
        self.assertEqual(edit_files, ["src/a.js", "src/b.py"])

    def test_big_js_file_shows_middle_function_under_cap(self):
        with tempfile.TemporaryDirectory() as repo:
            relevant = (
                "function reconcileLedgerEntries(entries) {\n"
                "  const ledgerTotal = sumLedger(entries);\n"
                "  return ledgerTotal;\n"
                "}\n"
            )
            content = filler_js(1000) + relevant + filler_js(1000, 1000)
            path = write(repo, "src/ledger.js", content)
            self.assertGreater(os.path.getsize(path), 100000)
            write(
                repo,
                "tests/ledger.test.js",
                "const ledger = require('../src/ledger');\n"
                "test('balances an empty ledger', () => {});\n",
            )
            spec = (
                "Fix reconcileLedgerEntries so ledger entries balance.\n\n"
                "Tests that fail now and must pass:\n"
                "- reconciles ledger entries when totals drift\n\n"
                "Edit only these files: src/ledger.js. "
                "Do not edit tests or other files.\n"
            )
            pack = context_pack.build_pack(repo, spec)
            self.assertLessEqual(len(pack), 12000)
            # The relevant function in the middle shows up, in the
            # outline with its line number and in a window.
            self.assertIn("Big-file mode", pack)
            self.assertIn(
                "1001: function reconcileLedgerEntries(entries) {", pack
            )
            self.assertIn("const ledgerTotal = sumLedger(entries);", pack)
            self.assertIn("Window lines shown:", pack)
            self.assertIn("The rest of the file was left out.", pack)
            # The far end of the file doesn't sneak in, and the
            # NOT FOUND name still gets its test-style excerpt.
            self.assertNotIn("filler1999", pack)
            self.assertIn(
                "NOT FOUND: `reconciles ledger entries when totals "
                "drift`",
                pack,
            )
            self.assertIn("tests/ledger.test.js", pack)

    def test_big_python_file_outline_and_windows(self):
        with tempfile.TemporaryDirectory() as repo:
            filler = "".join(
                "VALUE_%04d = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'\n" % i
                for i in range(800)
            )
            relevant = (
                "class LedgerReconciler:\n"
                "    pass\n"
                "\n"
                "def reconcile_ledger_entries(entries):\n"
                "    ledger_total = sum(entries)\n"
                "    return ledger_total\n"
            )
            write(repo, "ledger.py", filler + relevant + filler)
            write(
                repo,
                "tests/test_ledger.py",
                "from ledger import reconcile_ledger_entries\n",
            )
            spec = (
                "Fix the ledger reconciler.\n\n"
                "Tests that fail now and must pass:\n"
                "- test_reconcile_ledger_entries_balances\n\n"
                "Edit only these files: ledger.py. "
                "Do not edit tests or other files.\n"
            )
            pack = context_pack.build_pack(repo, spec, max_chars=8000)
            self.assertLessEqual(len(pack), 8000)
            self.assertIn("801: class LedgerReconciler:", pack)
            self.assertIn(
                "804: def reconcile_ledger_entries(entries):", pack
            )
            self.assertIn("ledger_total = sum(entries)", pack)
            self.assertIn("The rest of the file was left out.", pack)

    def test_not_found_lists_style_files_first_30_lines(self):
        with tempfile.TemporaryDirectory() as repo:
            write(
                repo,
                "src/store.js",
                "class Store {}\nmodule.exports = Repository;\n",
            )
            # Qualifies by name alone; no import of the edit file.
            style_by_name = ["// styleByName marker\n"]
            style_by_name += [
                "// filler line %d\n" % i for i in range(2, 30)
            ]
            style_by_name.append("// markerOnLine30\n")
            style_by_name.append("// markerOnLine31\n")
            write(
                repo,
                "tests/store.test.js",
                "".join(style_by_name),
            )
            # Qualifies by import alone; its name points elsewhere.
            write(
                repo,
                "tests/store.spec.js",
                "import { Store } from '../src/store';\n"
                "// styleByImport marker\n",
            )
            # Points at a different module, so it isn't listed.
            write(
                repo,
                "tests/unrelated.test.js",
                "import thing from '../src/other';\n"
                "// unrelatedStyle marker\n",
            )
            spec = (
                "Save records through the store.\n\n"
                "Tests that fail now and must pass:\n"
                "- saves a record when the store is empty\n\n"
                "Edit only these files: src/store.js. "
                "Do not edit tests or other files.\n"
            )
            pack = context_pack.build_pack(repo, spec)
            self.assertLessEqual(len(pack), 12000)
            self.assertIn(
                "NOT FOUND: `saves a record when the store is empty`",
                pack,
            )
            self.assertIn("styleByName marker", pack)
            self.assertIn("(first 30 lines)", pack)
            self.assertIn("markerOnLine30", pack)
            self.assertNotIn("markerOnLine31", pack)
            self.assertIn("styleByImport marker", pack)
            self.assertNotIn("unrelatedStyle marker", pack)

    def test_multiple_not_found_style_excerpt_shown_once(self):
        with tempfile.TemporaryDirectory() as repo:
            write(repo, "src/store.js", "class Store {}\n")
            write(
                repo,
                "tests/store.test.js",
                "// uniqueStyleMarker\n"
                "const store = require('../src/store');\n",
            )
            spec = (
                "Save records.\n\n"
                "Tests that fail now and must pass:\n"
                "- saves a record\n"
                "- deletes a record\n\n"
                "Edit only these files: src/store.js.\n"
            )
            pack = context_pack.build_pack(repo, spec)
            self.assertIn("NOT FOUND: `saves a record`", pack)
            self.assertIn("NOT FOUND: `deletes a record`", pack)
            self.assertEqual(pack.count("uniqueStyleMarker"), 1)
            self.assertIn("excerpt shown above", pack)

    def test_non_edit_cut_whole_before_edit_file_shrunk(self):
        with tempfile.TemporaryDirectory() as repo:
            edit_body = "".join(
                "const step%d = 'aaaaaaaaaaaaaaaaaaaa';\n" % i
                for i in range(60)
            ) + "// END_OF_EDIT_FILE\n"
            write(repo, "src/adder.js", edit_body)
            style = "".join(
                "// style line %02d aaaaaaaaaaaaaaaaaaaa\n" % i
                for i in range(30)
            )
            write(repo, "tests/adder.test.js", style)
            spec = (
                "Fix the adder.\n\n"
                "Tests that fail now and must pass:\n"
                "- adds numbers that aren't there yet\n\n"
                "Edit only these files: src/adder.js.\n"
            )
            full = context_pack.build_pack(repo, spec, max_chars=100000)
            cap = len(full) - 30
            pack = context_pack.build_pack(repo, spec, max_chars=cap)
            self.assertLessEqual(len(pack), cap)
            # Cutting non-edit content whole was enough, so the edit
            # file stays whole and never enters big-file mode.
            self.assertIn("END_OF_EDIT_FILE", pack)
            self.assertNotIn("Big-file mode", pack)
            self.assertIn("Cut to fit", pack)

    def test_two_big_edit_files_both_shrunk_neither_dropped(self):
        with tempfile.TemporaryDirectory() as repo:
            write(
                repo,
                "src/alpha.js",
                filler_js(800)
                + "function reconcileAlphaLedger() {\n"
                "  return alphaLedgerTotal;\n}\n"
                + filler_js(200, 800),
            )
            write(
                repo,
                "src/beta.js",
                filler_js(800)
                + "function reconcileBetaLedger() {\n"
                "  return betaLedgerTotal;\n}\n"
                + filler_js(200, 800),
            )
            spec = (
                "Fix alpha and beta ledger reconciliation.\n\n"
                "Tests that fail now and must pass:\n"
                "- reconciles alpha ledger totals\n"
                "- reconciles beta ledger totals\n\n"
                "Edit only these files: src/alpha.js, src/beta.js. "
                "Do not edit tests or other files.\n"
            )
            pack = context_pack.build_pack(repo, spec, max_chars=9000)
            self.assertLessEqual(len(pack), 9000)
            self.assertIn("### `src/alpha.js`", pack)
            self.assertIn("### `src/beta.js`", pack)
            self.assertEqual(pack.count("Big-file mode"), 2)
            self.assertIn("function reconcileAlphaLedger()", pack)
            self.assertIn("function reconcileBetaLedger()", pack)
            self.assertNotIn("Cut `src/alpha.js`", pack)
            self.assertNotIn("Cut `src/beta.js`", pack)

    def test_extract_identifiers_camel_snake_and_stopwords(self):
        identifiers = context_pack.extract_identifiers(
            "Fix the reconcileLedgerEntries and test_save_record_now "
            "handling so it doesn't fail",
            ["saves records gracefully"],
        )
        for expected in (
            "reconcile", "ledger", "entries", "reconcileledgerentries",
            "save", "record", "handling", "saves", "records",
            "gracefully",
        ):
            self.assertIn(expected, identifiers)
        for skipped in ("the", "fix", "test", "now", "fail"):
            self.assertNotIn(skipped, identifiers)

    def test_outline_entries_top_level_only(self):
        js_lines = [
            "function alpha() {}",
            "class Beta {}",
            "export const gamma = () => {};",
            "module.exports = alpha;",
            "exports.delta = alpha;",
            "const epsilon = () => {};",
            "const zeta = 42;",
            "  function nested() {}",
            "async function eta() {}",
            "export interface Theta {}",
            "type Iota = string;",
            "interface Kappa {}",
        ]
        numbers = [
            number
            for number, _text in context_pack.outline_entries(js_lines)
        ]
        self.assertEqual(numbers, [1, 2, 3, 4, 5, 6, 9, 10, 11, 12])
        py_lines = [
            "def alpha():",
            "class Beta:",
            "async def gamma():",
            "    def nested():",
            "VALUE = 42",
        ]
        numbers = [
            number
            for number, _text in context_pack.outline_entries(py_lines)
        ]
        self.assertEqual(numbers, [1, 2, 3])

    def test_hit_windows_merge_and_order_by_hits(self):
        lines = ["filler line %d" % i for i in range(100)]
        lines[9] = "ledger"
        lines[19] = "ledger entries reconcile"
        lines[79] = "ledger"
        windows = context_pack.hit_windows(
            lines, {"ledger", "entries", "reconcile"}
        )
        # The first two hits are within 15 lines of each other, so
        # their windows merge into one.
        self.assertEqual(len(windows), 2)
        ordered = context_pack._window_order(windows)
        self.assertEqual(ordered[0]["start"], 0)
        self.assertEqual(ordered[0]["end"], 35)
        self.assertEqual(
            ordered[0]["matched"], {"ledger", "entries", "reconcile"}
        )
        self.assertEqual(ordered[1]["start"], 64)
        self.assertEqual(ordered[1]["end"], 95)

    def test_no_identifier_match_shows_outline_and_start(self):
        with tempfile.TemporaryDirectory() as repo:
            write(
                repo,
                "src/plain.js",
                filler_js(400)
                + "function zebraStripe() {\n  return 1;\n}\n"
                + filler_js(400, 400),
            )
            spec = (
                "Quantum banana hammock tuning.\n\n"
                "Tests that fail now and must pass:\n"
                "- quantum banana hammock holds\n\n"
                "Edit only these files: src/plain.js.\n"
            )
            pack = context_pack.build_pack(repo, spec, max_chars=6000)
            self.assertLessEqual(len(pack), 6000)
            self.assertIn("No identifier from the spec", pack)
            self.assertIn("function zebraStripe()", pack)
            self.assertIn("filler0000", pack)
            self.assertIn("The rest of the file was left out.", pack)

    def test_outline_truncated_keeps_identifier_match(self):
        with tempfile.TemporaryDirectory() as repo:
            many = "".join(
                "function fillerFn%04d() { return %d; }\n" % (i, i)
                for i in range(600)
            )
            write(
                repo,
                "src/ledger.js",
                many
                + "function reconcileLedgerEntries() {\n"
                "  return ledgerMarker;\n}\n",
            )
            spec = (
                "Fix ledger entries reconciliation.\n\n"
                "Tests that fail now and must pass:\n"
                "- reconciles ledger entries\n\n"
                "Edit only these files: src/ledger.js.\n"
            )
            pack = context_pack.build_pack(repo, spec, max_chars=6000)
            self.assertLessEqual(len(pack), 6000)
            self.assertIn("Outline truncated: showing", pack)
            self.assertIn("function reconcileLedgerEntries()", pack)
            self.assertIn("return ledgerMarker;", pack)

    def test_long_lines_truncated_in_big_file_mode(self):
        with tempfile.TemporaryDirectory() as repo:
            long_line = (
                "const ledgerPayload = '" + "a" * 20000 + "';\n"
            )
            write(
                repo,
                "src/ledger.js",
                filler_js(400) + long_line + filler_js(400, 400),
            )
            spec = (
                "Fix the ledger payload handling.\n\n"
                "Tests that fail now and must pass:\n"
                "- handles the ledger payload\n\n"
                "Edit only these files: src/ledger.js.\n"
            )
            pack = context_pack.build_pack(repo, spec, max_chars=6000)
            self.assertLessEqual(len(pack), 6000)
            self.assertIn("ledgerPayload", pack)
            self.assertIn("[line truncated]", pack)

    def test_many_style_files_do_not_starve_the_edit_file(self):
        with tempfile.TemporaryDirectory() as repo:
            # Every line hits "ledger", so the identifier windows
            # merge into one giant window; the relevant function
            # sits in the middle of it.
            lines = [
                "const ledger%d = %d;\n" % (i, i) for i in range(3000)
            ]
            lines[1500] = (
                "function reconcileLedgerEntries() "
                "{ return ledgerEntriesTotal; }\n"
            )
            write(repo, "src/ledger.js", "".join(lines))
            # Eight qualifying style files at 30 lines each would
            # eat most of the cap if they weren't trimmed back.
            for i in range(8):
                write(
                    repo,
                    "tests/ledger%d.test.js" % i,
                    "const x = require('../src/ledger');\n"
                    + "// style filler aaaaaaaaaaaaaaaaaaaa\n" * 29,
                )
            spec = (
                "Fix ledger entries reconciliation.\n\n"
                "Tests that fail now and must pass:\n"
                "- reconciles ledger entries\n"
                "- saves ledger records\n\n"
                "Edit only these files: src/ledger.js. "
                "Do not edit tests or other files.\n"
            )
            pack = context_pack.build_pack(repo, spec)
            self.assertLessEqual(len(pack), 12000)
            self.assertIn("function reconcileLedgerEntries()", pack)
            self.assertIn("NOT FOUND: `reconciles ledger entries`", pack)
            self.assertIn("tests/ledger0.test.js", pack)

    def test_tiny_cap_still_holds_and_edit_file_present(self):
        with tempfile.TemporaryDirectory() as repo:
            write(
                repo,
                "src/ledger.js",
                filler_js(500)
                + "function reconcileLedgerEntries() {\n"
                "  return ledgerTotal;\n}\n"
                + filler_js(500, 500),
            )
            write(
                repo,
                "tests/ledger.test.js",
                "".join(
                    "// style line %02d aaaaaaaaaaaaaaaaaaaa\n" % i
                    for i in range(30)
                ),
            )
            spec = (
                "Fix ledger entries.\n\n"
                "Tests that fail now and must pass:\n"
                "- reconciles ledger entries\n\n"
                "Edit only these files: src/ledger.js.\n"
            )
            for cap in (2000, 1200, 900, 600):
                pack = context_pack.build_pack(
                    repo, spec, max_chars=cap
                )
                self.assertLessEqual(len(pack), cap)
                self.assertIn("### `src/ledger.js`", pack)


if __name__ == "__main__":
    unittest.main()
