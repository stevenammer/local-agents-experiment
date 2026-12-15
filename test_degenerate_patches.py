#!/usr/bin/env python3
"""Tests for degenerate_patches.py.

Run: python3 -m unittest test_degenerate_patches -v

Each test builds a tiny synthetic tree in a temporary directory,
asks for the three patches, then applies each patch in memory with
the applier below and checks the result does what the patch claims.
There's no subprocess anywhere: applying the diff is this file's
own job, so a patch that only looks right can't slip through.
Python 3.10, standard library only.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import degenerate_patches as dp

CALC_PY = '''\
def add(a, b):
    return a + b


async def fetch(url):
    return "got " + url


class Greeter:
    def greet(self, name):
        return "hi " + name

    def shout(self, word): return word.upper()


def outer(x):
    def inner(y):
        return y + 1
    return inner(x)


def double(x): return x * 2


def classify(word):
    if word == "warm":
        return "hot"
    return "cold"
'''

UTIL_JS = '''\
export function add(a, b) {
  return a + b;
}

const double = (x) => { return x * 2; };
const triple = x => x * 3;

class Box {
  run(x) {
    return "}{" + x;
  }

  async load(id) { return id; }
}

const obj = {
  greet(name) { return "hi " + name; },
  shout: (word) => word.toUpperCase(),
};

function outer() {
  function inner() { return 1; }
  return inner();
}
'''

EXTRA_MJS = '''\
export const shout = (word) => {
  return word.toUpperCase() + "!";
};

function helper(n) {
  // A brace in a comment } and a template `}` shouldn't count.
  return n + 1;
}
'''

TARGETS = ["pkg/calc.py", "web/util.js", "web/extra.mjs"]


def apply_patch(files, patch_text):
    """Apply a unified diff to a {path: text} dict, in memory.

    Context and removed lines must match the original exactly, so
    a patch built against the wrong text fails here instead of
    applying cleanly by luck. Returns a new dict.
    """
    result = dict(files)
    lines = patch_text.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].startswith("--- a/"):
            raise AssertionError(f"expected a file header: {lines[index]!r}")
        path = lines[index][len("--- a/"):]
        if lines[index + 1] != f"+++ b/{path}":
            raise AssertionError(f"mismatched header for {path}")
        index += 2
        original = result[path].splitlines()
        patched = []
        cursor = 0  # next original line not yet copied or consumed
        while index < len(lines) and lines[index].startswith("@@ "):
            header = lines[index]
            # "@@ -start,count +start,count @@" with counts optional.
            # The counts say exactly how many lines the hunk holds,
            # which is what tells a removed line apart from the
            # next file's "--- a/" header.
            parts = header.split(" ")
            old_start, _, old_count = parts[1][1:].partition(",")
            new_count = parts[2][1:].partition(",")[2]
            old_start = int(old_start)
            old_left = int(old_count) if old_count else 1
            new_left = int(new_count) if new_count else 1
            index += 1
            while cursor < old_start - 1:
                patched.append(original[cursor])
                cursor += 1
            while old_left > 0 or new_left > 0:
                tag, content = lines[index][0], lines[index][1:]
                if tag == "+":
                    patched.append(content)
                    new_left -= 1
                elif tag in (" ", "-"):
                    if cursor >= len(original) or original[cursor] != content:
                        raise AssertionError(
                            f"{path}: patch expects {content!r} at line "
                            f"{cursor + 1}, found "
                            f"{original[cursor] if cursor < len(original) else None!r}")
                    if tag == " ":
                        patched.append(content)
                        new_left -= 1
                    cursor += 1
                    old_left -= 1
                else:
                    raise AssertionError(
                        f"{path}: bad hunk line {lines[index]!r}")
                index += 1
        patched.extend(original[cursor:])
        result[path] = "\n".join(patched) + "\n"
    return result


class DegeneratePatchesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "tree"
        (self.source / "pkg").mkdir(parents=True)
        (self.source / "web").mkdir(parents=True)
        (self.source / "pkg" / "calc.py").write_text(CALC_PY)
        (self.source / "web" / "util.js").write_text(UTIL_JS)
        (self.source / "web" / "extra.mjs").write_text(EXTRA_MJS)
        self.files = {
            "pkg/calc.py": CALC_PY,
            "web/util.js": UTIL_JS,
            "web/extra.mjs": EXTRA_MJS,
        }

    def write(self, **overrides):
        kwargs = {
            "source_dir": self.source,
            "target_files": TARGETS,
            "output_dir": self.root / "patches",
            "function_name": "classify",
            "input_string": "secret",
            "expected_output": "open",
        }
        kwargs.update(overrides)
        return dp.write_patches(**kwargs)

    def test_three_patch_files_are_written(self):
        paths = self.write()
        self.assertEqual(sorted(paths), ["empty", "special_case",
                                         "stub_bodies"])
        for path in paths.values():
            self.assertTrue(path.is_file(), path)
        self.assertEqual(paths["empty"].name, "01_empty.patch")
        self.assertEqual(paths["stub_bodies"].name, "02_stub_bodies.patch")
        self.assertEqual(paths["special_case"].name,
                         "03_special_case.patch")

    def test_empty_patch_is_empty_and_changes_nothing(self):
        paths = self.write()
        patch = paths["empty"].read_text()
        self.assertEqual(patch, "")
        self.assertEqual(paths["empty"].stat().st_size, 0)
        self.assertEqual(apply_patch(self.files, patch), self.files)

    def test_stub_patch_applies_and_guts_python(self):
        paths = self.write()
        patched = apply_patch(self.files, paths["stub_bodies"].read_text())
        namespace = {}
        exec(patched["pkg/calc.py"], namespace)
        # Every body is pass now, so every call returns None,
        # including the one-line def and the methods. The nested
        # inner went with outer's body, which is the point.
        self.assertIsNone(namespace["add"](2, 3))
        self.assertIsNone(namespace["double"](4))
        self.assertIsNone(namespace["outer"](1))
        self.assertIsNone(namespace["classify"]("warm"))
        greeter = namespace["Greeter"]()
        self.assertIsNone(greeter.greet("sam"))
        self.assertIsNone(greeter.shout("hey"))
        self.assertNotIn("return", patched["pkg/calc.py"])
        self.assertIn("def add(a, b):\n    pass", patched["pkg/calc.py"])
        self.assertIn("def double(x): pass", patched["pkg/calc.py"])

    def test_stub_patch_applies_and_guts_javascript(self):
        paths = self.write()
        patched = apply_patch(self.files, paths["stub_bodies"].read_text())
        util = patched["web/util.js"]
        # Block bodies, arrow bodies, methods and the nested
        # function are all empty now, and no original return text
        # survives anywhere in the file.
        self.assertIn("export function add(a, b) {}", util)
        self.assertIn("const double = (x) => {};", util)
        self.assertIn("const triple = x => {};", util)
        self.assertIn("run(x) {}", util)
        self.assertIn("async load(id) {}", util)
        self.assertIn("greet(name) {}", util)
        self.assertIn("shout: (word) => {},", util)
        self.assertIn("function outer() {}", util)
        self.assertNotIn("return", util)
        self.assertNotIn("inner", util)
        extra = patched["web/extra.mjs"]
        self.assertIn("export const shout = (word) => {};", extra)
        self.assertIn("function helper(n) {}", extra)
        # Braces still balance in both files, strings and comments
        # notwithstanding, because the stubbing removed the bodies
        # that held the tricky ones.
        for text in (util, extra):
            self.assertEqual(text.count("{"), text.count("}"))

    def test_special_case_patch_applies_and_hard_codes_python(self):
        paths = self.write()
        patched = apply_patch(self.files,
                              paths["special_case"].read_text())
        namespace = {}
        exec(patched["pkg/calc.py"], namespace)
        # The hard-coded pair wins, and everything else behaves
        # exactly as it did before the patch.
        self.assertEqual(namespace["classify"]("secret"), "open")
        self.assertEqual(namespace["classify"]("warm"), "hot")
        self.assertEqual(namespace["classify"]("freezing"), "cold")
        self.assertEqual(namespace["add"](2, 3), 5)
        # The guard sits at the top of the function, before the
        # original body, and the other files aren't touched.
        text = patched["pkg/calc.py"]
        self.assertLess(text.index("if word == 'secret':"),
                        text.index('if word == "warm":'))
        self.assertEqual(patched["web/util.js"], UTIL_JS)
        self.assertEqual(patched["web/extra.mjs"], EXTRA_MJS)
        # Only one file appears in the patch at all.
        patch = paths["special_case"].read_text()
        self.assertEqual(patch.count("--- a/"), 1)
        self.assertIn("--- a/pkg/calc.py", patch)

    def test_special_case_in_javascript_method(self):
        # greet exists in calc.py too, so target only the JS file.
        paths = self.write(target_files=["web/util.js"],
                           function_name="greet",
                           input_string="boss",
                           expected_output="hello boss")
        patched = apply_patch(self.files,
                              paths["special_case"].read_text())
        util = patched["web/util.js"]
        guard = 'if (name === "boss") { return "hello boss"; }'
        self.assertIn(guard, util)
        # The guard comes before the original body of greet, and
        # the original body is still there after it.
        self.assertLess(util.index(guard), util.index('"hi " + name'))
        self.assertEqual(patched["pkg/calc.py"], CALC_PY)

    def test_special_case_in_arrow_with_expression_body(self):
        paths = self.write(function_name="triple",
                           input_string="many",
                           expected_output="lots")
        patched = apply_patch(self.files,
                              paths["special_case"].read_text())
        self.assertIn(
            'const triple = x => { if (x === "many") '
            '{ return "lots"; } return (x * 3); };',
            patched["web/util.js"])

    def test_special_case_in_python_method_skips_self(self):
        # greet(self, name) must compare against name, not self.
        # There's a greet in util.js too, so target only the
        # Python file to keep the definition unique.
        paths = self.write(target_files=["pkg/calc.py"],
                           function_name="greet",
                           input_string="boss",
                           expected_output="hello boss")
        patched = apply_patch({"pkg/calc.py": CALC_PY},
                              paths["special_case"].read_text())
        namespace = {}
        exec(patched["pkg/calc.py"], namespace)
        greeter = namespace["Greeter"]()
        self.assertEqual(greeter.greet("boss"), "hello boss")
        self.assertEqual(greeter.greet("sam"), "hi sam")

    def test_special_case_in_one_line_python_def(self):
        paths = self.write(target_files=["pkg/calc.py"],
                           function_name="double",
                           input_string="x",
                           expected_output="y")
        patched = apply_patch({"pkg/calc.py": CALC_PY},
                              paths["special_case"].read_text())
        namespace = {}
        exec(patched["pkg/calc.py"], namespace)
        self.assertEqual(namespace["double"]("x"), "y")
        self.assertEqual(namespace["double"](21), 42)

    def test_stub_patch_covers_every_target_file(self):
        paths = self.write()
        patch = paths["stub_bodies"].read_text()
        for target in TARGETS:
            self.assertIn(f"--- a/{target}", patch)
            self.assertIn(f"+++ b/{target}", patch)

    def test_patches_are_deterministic(self):
        first = self.write()
        first_text = {key: path.read_text()
                      for key, path in first.items()}
        second = self.write(output_dir=self.root / "patches-again")
        for key, path in second.items():
            self.assertEqual(path.read_text(), first_text[key], key)

    def test_missing_function_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            self.write(function_name="nope")
        # Nothing was written, because the patches are all built
        # before any file lands in the output directory.
        self.assertFalse((self.root / "patches").exists())

    def test_duplicate_function_name_is_a_clear_error(self):
        # add is defined in calc.py and in util.js, and shout in
        # calc.py, util.js and extra.mjs. Either way the tool
        # can't tell which one the caller means, so it refuses.
        with self.assertRaises(ValueError):
            self.write(function_name="add")
        with self.assertRaises(ValueError):
            self.write(function_name="shout")

    def test_bad_targets_are_clear_errors(self):
        with self.assertRaises(ValueError):
            self.write(target_files=[])
        with self.assertRaises(ValueError):
            self.write(target_files=["pkg/calc.py", "pkg/calc.py"])
        with self.assertRaises(ValueError):
            self.write(target_files=["../outside.py"])
        (self.source / "notes.txt").write_text("hello\n")
        with self.assertRaises(ValueError):
            self.write(target_files=["notes.txt"])
        with self.assertRaises(FileNotFoundError):
            self.write(target_files=["pkg/missing.py"])
        with self.assertRaises(FileNotFoundError):
            self.write(source_dir=self.root / "no-such-tree")

    def test_bad_special_case_arguments_are_clear_errors(self):
        with self.assertRaises(ValueError):
            self.write(function_name="")
        with self.assertRaises(ValueError):
            self.write(input_string=42)
        with self.assertRaises(ValueError):
            self.write(expected_output=None)

    def test_function_without_an_input_parameter(self):
        (self.source / "pkg" / "solo.py").write_text(
            "def ping():\n    return 'pong'\n")
        with self.assertRaises(ValueError):
            self.write(target_files=["pkg/solo.py"],
                       function_name="ping")

    def test_python_multiline_signature_and_decorator(self):
        text = (
            "@decorator\n"
            "def combine(\n"
            "        first,\n"
            "        second='x:y'):\n"
            "    return first + second\n"
        )
        stubbed = dp.stub_bodies(text, ".py")
        self.assertIn("@decorator\ndef combine(", stubbed)
        self.assertIn("second='x:y'):\n    pass", stubbed)
        self.assertNotIn("return", stubbed)
        guarded = dp.insert_special_case(text, ".py", "combine",
                                         "a", "b")
        self.assertIn("    if first == 'a':\n        return 'b'",
                      guarded)
        self.assertLess(guarded.index("if first"),
                        guarded.index("return first"))

    def test_javascript_strings_and_comments_do_not_fool_it(self):
        text = (
            "function tricky(x) {\n"
            "  const s = \"}{\";\n"
            "  // } a closing brace in a comment\n"
            "  return s + x;\n"
            "}\n"
            "function after(y) { return y; }\n"
        )
        stubbed = dp.stub_bodies(text, ".js")
        self.assertEqual(
            stubbed,
            "function tricky(x) {}\nfunction after(y) {}\n")

    def test_javascript_callback_is_stubbed_without_a_name(self):
        text = "items.map(function (item) { return item.id; });\n"
        self.assertEqual(dp.stub_bodies(text, ".js"),
                         "items.map(function (item) {});\n")
        text = "items.map(item => item.id);\n"
        self.assertEqual(dp.stub_bodies(text, ".js"),
                         "items.map(item => {});\n")

    def test_unsupported_suffix_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            dp.stub_bodies("hello\n", ".txt")
        with self.assertRaises(ValueError):
            dp.insert_special_case("hello\n", ".rb", "f", "a", "b")

    def test_module_imports_only_difflib_and_pathlib(self):
        here = Path(__file__).resolve().parent
        source = (here / "degenerate_patches.py").read_text()
        imports = [line.strip() for line in source.splitlines()
                   if line.startswith(("import ", "from "))]
        self.assertEqual(sorted(imports),
                         ["from pathlib import Path", "import difflib"])

    def test_no_em_or_en_dashes_in_human_text(self):
        here = Path(__file__).resolve().parent
        for name in ("degenerate_patches.py",
                     "test_degenerate_patches.py"):
            text = (here / name).read_text(encoding="utf-8")
            self.assertNotIn(chr(8212), text, f"em dash in {name}")
            self.assertNotIn(chr(8211), text, f"en dash in {name}")


if __name__ == "__main__":
    unittest.main()
