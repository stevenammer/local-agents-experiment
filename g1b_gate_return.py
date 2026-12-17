"""PROPOSED, not wired into any run or into the Kaggle cell.

Finding (Dec 16, offline, real mini-swe-agent 2.4.6): the live runs use
agent_class interactive. Its execute_actions pads every call that didn't
return an output with "action was not executed" (returncode -1) in a finally
block. G1bEnv delivers a rejection by raising, so the rejected submit gets two
tool replies: first "action was not executed", then "NO_PATCH ...".

This subclass delivers the rejection as the submit's own command output
instead (returncode 1, same text, same g1b_* extra keys), so each call gets
exactly one reply under both the interactive and the default agent. Gate
logic, rejection cap and outcomes are unchanged (it reuses G1bEnv).
"""
from minisweagent.exceptions import InterruptAgentFlow, Submitted
from g1b_gate import G1bEnv


class G1bEnvReturn(G1bEnv):
    def execute(self, action, *a, **k):
        try:
            return super().execute(action, *a, **k)
        except InterruptAgentFlow as e:
            m = e.messages[0] if e.messages else {}
            if isinstance(e, Submitted) or "g1b_rejection" not in m.get("extra", {}):
                raise
            self.history.append((action.get("command", "").strip(), 1))
            return {"output": m["content"], "returncode": 1, "exception_info": "", "extra": dict(m["extra"])}
