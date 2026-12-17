"""Env-level check of G1bEnvReturnV2 against real mini-swe-agent 2.4.6: comment-only submit is refused (returned as rc 1), real fix submits."""
import os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from minisweagent.exceptions import Submitted
from g1b2_gate import G1bEnvReturnV2
import g1b_gate

SUB = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
class Env(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        subprocess.run("git init -q && git config user.email t@t && git config user.name t && printf 'function f(a) {\\n  return a + 1;\\n}\\n' > a.js && git add -A && git commit -qm b", shell=True, cwd=self.d, check=True)
        self.env = G1bEnvReturnV2(cwd=self.d); self.env.reset()
    def test_comment_only_refused_then_real_fix_submits(self):
        self.env.execute({"command": "sed -i '1i // fixed' a.js"})
        out = self.env.execute({"command": SUB})
        self.assertEqual(out["returncode"], 1); self.assertTrue(out["output"].startswith("NO_PATCH"))
        self.assertIn("COMMENT_ONLY", self.env.log); self.assertEqual(self.env.comment_only, [["a.js"]]); self.assertEqual(out["extra"]["g1b_comment_only"], ["a.js"])
        self.assertIs(g1b_gate.meaningful_changes.__name__, "meaningful_changes")  # v1 counter restored
        self.env.execute({"command": "sed -i 's/a + 1/a + 2/' a.js"})
        with self.assertRaises(Submitted): self.env.execute({"command": SUB})
        self.assertEqual(self.env.outcome, "PATCH")
    def test_cap_then_clean_empty(self):
        for i in range(2):
            self.assertEqual(self.env.execute({"command": SUB})["returncode"], 1)
        with self.assertRaises(Submitted): self.env.execute({"command": SUB})
        self.assertEqual(self.env.outcome, "CLEAN_SUBMIT_EMPTY")
if __name__ == "__main__": unittest.main()
