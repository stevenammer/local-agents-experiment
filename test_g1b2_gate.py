"""Offline tests for g1b2_gate: Muse's 12 cases (COMMENT_GATE_Q65) plus v1 behaviour kept."""
import os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from g1b2_gate import meaningful_changes_v2

def sh(cwd, c): subprocess.run(c, shell=True, cwd=cwd, check=True, capture_output=True)

class Cases(unittest.TestCase):
    def repo(self, files):
        d = tempfile.mkdtemp(); sh(d, "git init -q && git config user.email t@t && git config user.name t")
        for p, t in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, p)) or d, exist_ok=True); open(os.path.join(d, p), "w").write(t)
        sh(d, "git add -A && git commit -qm base"); return d
    def edit(self, d, p, t): open(os.path.join(d, p), "w").write(t)
    def counted(self, d): return meaningful_changes_v2(d)[0]

    JS = "function f(a) {\n  return a + 1;\n}\n"
    def test01_js_two_comment_lines(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", "// fix\n// more\n" + self.JS); self.assertEqual(self.counted(d), [])
    def test02_js_block_comment(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", "/*\n * note\n */\n" + self.JS); self.assertEqual(self.counted(d), [])
    def test03_comment_plus_code(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", "// fix\n" + self.JS.replace("a + 1", "a + 2")); self.assertEqual(self.counted(d), ["a.js"])
    def test04_trailing_comment_on_code(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", self.JS.replace("a + 1;", "a + 2; // fixed")); self.assertEqual(self.counted(d), ["a.js"])
    def test05_py_hash_comment(self):
        d = self.repo({"a.py": "def f():\n    return 1\n"}); self.edit(d, "a.py", "# note\ndef f():\n    return 1\n"); self.assertEqual(self.counted(d), [])
    def test06_docstring_deferred(self):
        # Docstring gating is deferred: a docstring-only change still COUNTS in v2 (documented gap)
        d = self.repo({"a.py": "def f():\n    return 1\n"}); self.edit(d, "a.py", 'def f():\n    """doc"""\n    return 1\n'); self.assertEqual(self.counted(d), ["a.py"])
    def test07_sh_comment_and_shebang(self):
        d = self.repo({"a.sh": "#!/bin/sh\necho hi\n"}); self.edit(d, "a.sh", "#!/bin/sh\n# note\necho hi\n"); self.assertEqual(self.counted(d), [])
        self.edit(d, "a.sh", "#!/bin/bash\necho hi\n"); self.assertEqual(self.counted(d), ["a.sh"])
    def test08_js_reindent(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", self.JS.replace("  return", "    return")); self.assertEqual(self.counted(d), [])
    def test09_py_dedent(self):
        d = self.repo({"a.py": "def f():\n    if 1:\n        return 1\n    return 2\n"})
        self.edit(d, "a.py", "def f():\n    if 1:\n        return 1\n        return 2\n"); self.assertEqual(self.counted(d), ["a.py"])
    def test10_json_value(self):
        d = self.repo({"a.json": '{"a": 1}\n'}); self.edit(d, "a.json", '{"a": 2}\n'); self.assertEqual(self.counted(d), ["a.json"])
    def test11_yaml_comment_only(self):
        d = self.repo({"a.yaml": "a: 1\n"}); self.edit(d, "a.yaml", "# note\na: 1\n"); self.assertEqual(self.counted(d), [])
    def test12_ts_function_deletion(self):
        d = self.repo({"a.ts": "export function g() {\n  return 1;\n}\nexport const x = 1;\n"})
        self.edit(d, "a.ts", "export const x = 1;\n"); self.assertEqual(self.counted(d), ["a.ts"])
    # v1 behaviour kept
    def test13_untracked_comment_only_and_real(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "n.js", "// only\n"); self.assertEqual(self.counted(d), [])
        self.edit(d, "m.js", "export const y = 2;\n"); self.assertEqual(self.counted(d), ["m.js"])
    def test14_tests_skipped_and_outside(self):
        d = self.repo({"src/a.js": self.JS, "tests/t.js": "x\n"})
        self.edit(d, "tests/t.js", "y\n"); self.edit(d, "src/a.js", self.JS.replace("1", "3"))
        self.assertEqual(meaningful_changes_v2(d, ["lib/"])[:2], ([], ["src/a.js"]))
    def test15_comment_deletion_only(self):
        d = self.repo({"a.js": "// old\n" + self.JS}); self.edit(d, "a.js", self.JS); self.assertEqual(self.counted(d), [])
    def test16_blank_lines_only_py(self):
        d = self.repo({"a.py": "x = 1\n"}); self.edit(d, "a.py", "\n\nx = 1\n\n"); self.assertEqual(self.counted(d), [])
    def test17_skipped_reported(self):
        d = self.repo({"a.js": self.JS}); self.edit(d, "a.js", "// c\n" + self.JS); self.assertEqual(meaningful_changes_v2(d)[2], ["a.js"])

if __name__ == "__main__": unittest.main(verbosity=1)
