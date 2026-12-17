#!/usr/bin/env python3
"""Offline tests for readout.py. Fake receipts and fake keys only.

Run from this directory:
    python3 -m unittest test_readout -v
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import readout

# Distinctive fake keys. They must never appear in any output.
KEY_A = "FAKEKEY-ALPHA-9z9z"
KEY_B = "FAKEKEY-BRAVO-8y8y"
KEY_C = "FAKEKEY-CHARLIE-7x7x"
KEY_D = "FAKEKEY-DELTA-6w6w"
KEY_E = "FAKEKEY-ECHO-5v5v"
KEY_F = "FAKEKEY-FOXTROT-4u4u"
ALL_KEYS = [KEY_A, KEY_B, KEY_C, KEY_D, KEY_E, KEY_F]
LABELS = dict(zip(ALL_KEYS, "ABCDEF"))


def gate(outcome, rejections=0, comment_only=None, turns=3, dup=0):
    """A fake gate dict. comment_only=None means the field is absent."""
    result = {
        "environment_type": "fake-env",
        "agent_type": "fake-agent",
        "rejections": rejections,
        "outcome": outcome,
        "dup_tool_replies": dup,
        "assistant_turns": turns,
    }
    if comment_only is not None:
        result["comment_only_rejections"] = comment_only
    return result


def task(rc=0, patch_bytes=0, minutes=1.5, log_tail="done", gate_dict=None, sha="fake-sha"):
    """A fake task record. gate_dict=None means an ungated run."""
    record = {
        "rc": rc,
        "patch_bytes": patch_bytes,
        "minutes": minutes,
        "patch_sha256": sha,
        "log_tail": log_tail,
    }
    if gate_dict is not None:
        record["gate"] = gate_dict
    return record


def receipt(tasks):
    """A fake receipt wrapping a tasks dict."""
    return {
        "total_min": 42.0,
        "steps": {"setup": {"ok": True, "sec": 1.0, "result": "ok"}},
        "passed": True,
        "tasks": tasks,
    }


def diff(path, added=(), removed=()):
    """A small git-style unified diff for one file."""
    lines = [
        f"diff --git a/{path} b/{path}",
        f"--- a/{path}",
        f"+++ b/{path}",
        "@@ -1,3 +1,3 @@",
    ]
    lines += [f"-{line}" for line in removed]
    lines += [f"+{line}" for line in added]
    return "\n".join(lines) + "\n"


class ReadoutCase(unittest.TestCase):
    """Base case with a temp dir and a helper that runs readout.main."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.counter = 0

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def write_json(self, name, value):
        return self.write(name, json.dumps(value))

    def run_readout(self, receipts, labels=None, patches=None):
        """Run readout.main on fake receipts. Returns (code, stdout, stderr).

        patches maps a spec head ("C" or "2:C") to patch text, or to None
        for a patch path that doesn't exist.
        """
        self.counter += 1
        labels_path = self.write_json(f"labels{self.counter}.json", labels or LABELS)
        argv = ["--labels", labels_path]
        for head, text in (patches or {}).items():
            if text is None:
                patch_path = str(self.dir / f"missing-{head.replace(':', '-')}.diff")
            else:
                patch_path = self.write(
                    f"patch{self.counter}-{head.replace(':', '-')}.diff", text
                )
            argv += ["--patch", f"{head}={patch_path}"]
        for index, value in enumerate(receipts, start=1):
            argv.append(self.write_json(f"receipt{self.counter}-{index}.json", value))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = readout.main(argv, out=out)
        return code, out.getvalue(), err.getvalue()

    def row_line(self, output, letter, after=None):
        """First table row for a letter, optionally after a marker line."""
        lines = output.splitlines()
        if after is not None:
            start = next(i for i, line in enumerate(lines) if after in line)
            lines = lines[start:]
        for line in lines:
            if line.split()[:1] == [letter]:
                return line
        self.fail(f"no row for {letter} in output:\n{output}")


class EndingTests(ReadoutCase):
    """Every ending, gated and ungated, plus the totals."""

    def test_gated_run_every_ending_and_total(self):
        tasks = {
            KEY_A: task(rc=1, log_tail="traceback", gate_dict=gate(None)),
            KEY_B: task(rc=124, minutes=25.0, log_tail="Reached step limit",
                        gate_dict=gate(None)),
            KEY_C: task(gate_dict=gate("CLEAN_SUBMIT_EMPTY", rejections=2)),
            KEY_D: task(gate_dict=gate("NO_CHANGE_JUSTIFIED")),
            KEY_E: task(patch_bytes=300, gate_dict=gate("PATCH", rejections=1, comment_only=1)),
            KEY_F: task(patch_bytes=900, gate_dict=gate("PATCH")),
        }
        code, out, err = self.run_readout(
            [receipt(tasks)],
            patches={
                "E": diff("src/app.js", added=["// handle the empty case"]),
                "F": diff("src/app.js", added=["if (!input) return [];"]),
            },
        )
        self.assertEqual(code, 0, err)
        self.assertIn("crash", self.row_line(out, "A"))
        self.assertIn("cap", self.row_line(out, "B"))
        self.assertIn("CLEAN_SUBMIT_EMPTY", self.row_line(out, "C"))
        self.assertIn("NO_CHANGE_JUSTIFIED", self.row_line(out, "D"))
        self.assertIn("PATCH junk", self.row_line(out, "E"))
        self.assertIn("PATCH real", self.row_line(out, "F"))
        # crash + cap + clean empty + junk. Justified and real don't count.
        self.assertIn("Non-accepted total: 4", out)
        self.assertIn("PATCH junk 1 + CLEAN_SUBMIT_EMPTY 1 + EMPTY 0 + cap 1 + crash 1", out)
        self.assertIn("Rejections: 3 total from 6 of 6", out)
        self.assertIn("Comment-only rejections: 1 total from 1 of 6", out)

    def test_patch_unjudged_without_patch_file_isnt_accepted(self):
        tasks = {KEY_A: task(patch_bytes=500, gate_dict=gate("PATCH"))}
        code, out, _ = self.run_readout([receipt(tasks)])
        self.assertEqual(code, 0)
        self.assertIn("PATCH unjudged", self.row_line(out, "A"))
        self.assertIn("Non-accepted total: 0", out)
        self.assertIn("count as neither accepted nor non-accepted", out)
        self.assertIn("could rise to 1", out)

    def test_ungated_empty_patch_and_crash(self):
        tasks = {
            KEY_A: task(rc=0, patch_bytes=0),
            KEY_B: task(rc=0, patch_bytes=400),
            KEY_C: task(rc=0, patch_bytes=400),
            KEY_D: task(rc=2, log_tail="boom"),
        }
        code, out, _ = self.run_readout(
            [receipt(tasks)],
            patches={"C": diff("src/app.py", added=["# just a note"])},
        )
        self.assertEqual(code, 0)
        self.assertIn("EMPTY", self.row_line(out, "A"))
        self.assertIn("PATCH unjudged", self.row_line(out, "B"))
        self.assertIn("PATCH junk", self.row_line(out, "C"))
        self.assertIn("crash", self.row_line(out, "D"))
        self.assertIn("gate present for 0 of 4", out)
        self.assertIn("Rejections: - (ungated run", out)
        # EMPTY counts in the total, so the ungated run can't hide empties.
        self.assertIn("Non-accepted total: 3", out)

    def test_cap_beats_crash_when_no_submit(self):
        for log_tail in ("Time limit exceeded", "max_steps reached", "hit the step cap"):
            with self.subTest(log_tail=log_tail):
                row = readout.classify_task(
                    task(rc=124, log_tail=log_tail, gate_dict=gate(None)), "A", None, None
                )
                self.assertEqual(row.ending, "cap")

    def test_real_cap_wording_is_a_cap(self):
        # Exact shapes from canary.py's 25-minute timeout and mini 2.4.6's limit exit.
        tails = (
            "TimeoutExpired(['mini', '-c', 'mini.yaml', '-m', 'openai/qwen', '-t', 'x', '-y', '--exit-immediately'], 1500)",
            "Exit:\nLimitsExceeded\nSaved trajectory to '/root/.config/mini-swe-agent/last_mini_run.traj.json'",
        )
        for log_tail in tails:
            with self.subTest(log_tail=log_tail[:30]):
                row = readout.classify_task(
                    task(rc=-1, log_tail=log_tail, gate_dict=gate(None)), "A", None, None
                )
                self.assertEqual(row.ending, "cap")

    def test_context_overflow_stays_a_crash(self):
        row = readout.classify_task(
            task(rc=1, log_tail="ContextWindowExceededError: request (65720 tokens) exceeds the available context size (65536 tokens)", gate_dict=gate(None)),
            "A", None, None,
        )
        self.assertEqual(row.ending, "crash")

    def test_bare_timeout_isnt_a_cap(self):
        row = readout.classify_task(
            task(rc=1, log_tail="test timeout after 30s", gate_dict=gate(None)),
            "A", None, None,
        )
        self.assertEqual(row.ending, "crash")

    def test_submit_beats_cap_marker_and_nonzero_rc(self):
        row = readout.classify_task(
            task(rc=1, patch_bytes=100, log_tail="Reached step limit",
                 gate_dict=gate("PATCH")),
            "A", diff("src/app.js", added=["return 1;"]), None,
        )
        self.assertEqual(row.ending, "PATCH real")
        self.assertTrue(any("submit ending wins" in note for note in row.notes))

    def test_crash_with_patch_bytes_is_noted(self):
        row = readout.classify_task(
            task(rc=1, patch_bytes=100, gate_dict=gate(None)), "A", None, None
        )
        self.assertEqual(row.ending, "crash")
        self.assertTrue(any("counted as crash" in note for note in row.notes))

    def test_inconsistent_patch_outcome_with_zero_bytes(self):
        row = readout.classify_task(
            task(patch_bytes=0, gate_dict=gate("PATCH")), "A", None, None
        )
        self.assertEqual(row.ending, "CLEAN_SUBMIT_EMPTY")
        self.assertTrue(any("inconsistent" in note for note in row.notes))

    def test_inconsistent_empty_outcome_with_bytes_is_judged_as_patch(self):
        row = readout.classify_task(
            task(patch_bytes=200, gate_dict=gate("NO_CHANGE_JUSTIFIED")),
            "A", diff("src/app.js", added=["// only a comment"]), None,
        )
        self.assertEqual(row.ending, "PATCH junk")
        self.assertTrue(any("inconsistent" in note for note in row.notes))

    def test_gated_no_outcome_no_patch_is_unknown_not_empty(self):
        row = readout.classify_task(task(gate_dict=gate(None)), "A", None, None)
        self.assertEqual(row.ending, "UNKNOWN")

    def test_missing_fields_print_not_opened_and_dont_crash(self):
        tasks = {KEY_A: {}, KEY_B: {"gate": {}}}
        code, out, err = self.run_readout([receipt(tasks)])
        self.assertEqual(code, 0, err)
        self.assertIn("UNKNOWN", self.row_line(out, "A"))
        self.assertIn("NOT OPENED", self.row_line(out, "A"))
        self.assertIn("rejections NOT OPENED", self.row_line(out, "B"))
        self.assertIn("gate outcome NOT OPENED", self.row_line(out, "B"))

    def test_ending_counts_include_zero_endings(self):
        tasks = {KEY_A: task(gate_dict=gate("NO_CHANGE_JUSTIFIED"))}
        _, out, _ = self.run_readout([receipt(tasks)])
        for ending in readout.ENDING_ORDER:
            self.assertIn(ending, out)


class JunkTests(unittest.TestCase):
    """The Q65 comment and blank line rule, case by case."""

    def verdict(self, text):
        return readout.judge_patch(text)[0]

    def test_js_line_comments_are_junk(self):
        text = diff("src/app.js", added=["// handle the empty case", "// see the thread"])
        self.assertEqual(self.verdict(text), "junk")

    def test_js_block_comment_middle_lines_are_junk(self):
        text = diff("src/app.js", added=["/*", " * Workaround.", " */"])
        self.assertEqual(self.verdict(text), "junk")

    def test_js_block_state_carries_from_context(self):
        text = (
            "diff --git a/src/app.js b/src/app.js\n"
            "--- a/src/app.js\n+++ b/src/app.js\n@@ -1,3 +1,4 @@\n"
            " /*\n+still inside the block\n */\n"
        )
        self.assertEqual(self.verdict(text), "junk")

    def test_js_comment_plus_code_is_real(self):
        text = diff("src/app.js", added=["// guard", "if (!input) return [];"])
        self.assertEqual(self.verdict(text), "real")

    def test_js_trailing_comment_on_code_line_is_real(self):
        text = diff("src/app.js", removed=["return total;"],
                    added=["return total; // includes tax now"])
        self.assertEqual(self.verdict(text), "real")

    def test_python_comment_junk_code_and_docstring_real(self):
        self.assertEqual(self.verdict(diff("src/app.py", added=["# TODO"])), "junk")
        self.assertEqual(self.verdict(diff("src/app.py", added=["return 1"])), "real")
        # Docstring-only counts as a change for now; that call is deferred.
        text = diff("src/app.py", added=['"""Return the parsed config."""'])
        self.assertEqual(self.verdict(text), "real")

    def test_shell_comment_junk_shebang_real(self):
        self.assertEqual(self.verdict(diff("run.sh", added=["# run nightly"])), "junk")
        text = diff("run.sh", removed=["#!/bin/sh"], added=["#!/bin/bash"])
        self.assertEqual(self.verdict(text), "real")

    def test_yaml_comment_junk_json_change_real(self):
        self.assertEqual(self.verdict(diff("conf.yaml", added=["# a note"])), "junk")
        text = diff("conf.json", removed=['"timeout": 30'], added=['"timeout": 60'])
        self.assertEqual(self.verdict(text), "real")

    def test_blank_only_is_junk_and_removed_code_is_real(self):
        self.assertEqual(self.verdict(diff("src/app.ts", added=["", "   "])), "junk")
        text = diff("src/app.ts", removed=["function gone() {", "  return 1;", "}"])
        self.assertEqual(self.verdict(text), "real")

    def test_reindent_junk_in_js_real_in_python(self):
        js = diff("src/app.js", removed=["  return 1;"], added=["    return 1;"])
        self.assertEqual(self.verdict(js), "junk")
        py = diff("src/app.py", removed=["        return 1"], added=["    return 1"])
        self.assertEqual(self.verdict(py), "real")

    def test_one_real_file_makes_mixed_patch_real(self):
        text = diff("src/app.js", added=["// note"]) + diff("src/app.py", added=["x = 1"])
        self.assertEqual(self.verdict(text), "real")

    def test_plain_unified_diff_with_two_files(self):
        text = (
            "--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1,2 @@\n x = 1\n+# note\n"
            "--- a/src/app.js\n+++ b/src/app.js\n@@ -1 +1,2 @@\n let x = 1;\n+// note\n"
        )
        self.assertEqual(self.verdict(text), "junk")

    def test_rename_mode_binary_and_deleted_file_are_real(self):
        cases = [
            "diff --git a/old.js b/new.js\nsimilarity index 100%\nrename from old.js\nrename to new.js\n",
            "diff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\n",
            "diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n",
            "diff --git a/src/app.js b/src/app.js\ndeleted file mode 100644\n"
            "--- a/src/app.js\n+++ /dev/null\n@@ -1 +0,0 @@\n-// only a comment\n",
        ]
        for text in cases:
            with self.subTest(text=text.splitlines()[0]):
                self.assertEqual(self.verdict(text), "real")

    def test_empty_or_non_diff_patch_is_unjudged(self):
        self.assertEqual(self.verdict(""), "unjudged")
        self.assertEqual(self.verdict("this isn't a diff\n"), "unjudged")

    def test_test_only_patch_is_noted_not_junk(self):
        text = diff("tests/test_app.py", added=["assert add(1, 2) == 3"])
        verdict, notes = readout.judge_patch(text)
        self.assertEqual(verdict, "real")
        self.assertTrue(any("test-only" in note for note in notes))


class TransitionTests(ReadoutCase):
    """Unchanged, X to Y, absent letters, and consecutive pairs."""

    def test_unchanged_and_changed_transitions(self):
        run1 = receipt({
            KEY_A: task(rc=0, patch_bytes=0, sha="sha-a1"),
            KEY_B: task(patch_bytes=900, gate_dict=gate("PATCH"), sha="sha-b"),
            KEY_C: task(rc=124, log_tail="step limit hit", gate_dict=gate(None)),
        })
        run2 = receipt({
            KEY_A: task(patch_bytes=300, gate_dict=gate("PATCH"), sha="sha-a2"),
            KEY_B: task(patch_bytes=900, gate_dict=gate("PATCH"), sha="sha-b"),
            KEY_C: task(rc=124, log_tail="step limit hit", gate_dict=gate(None)),
        })
        code, out, _ = self.run_readout(
            [run1, run2],
            patches={
                "1:B": diff("src/app.js", added=["return 1;"]),
                "2:A": diff("src/app.js", added=["// only a comment"]),
                "2:B": diff("src/app.js", added=["return 1;"]),
            },
        )
        self.assertEqual(code, 0)
        self.assertIn("Transitions: run 1 to run 2", out)
        self.assertIn("EMPTY to PATCH junk", self.row_line(out, "A", after="Transitions"))
        self.assertIn("unchanged", self.row_line(out, "B", after="Transitions"))
        self.assertIn("patch sha same", self.row_line(out, "B", after="Transitions"))
        self.assertIn("unchanged", self.row_line(out, "C", after="Transitions"))
        self.assertIn("Transition summary: EMPTY to PATCH junk 1; unchanged 2", out)

    def test_three_runs_print_consecutive_pairs_only(self):
        runs = [receipt({KEY_A: task(rc=0, patch_bytes=0)}) for _ in range(3)]
        _, out, _ = self.run_readout(runs)
        self.assertIn("Transitions: run 1 to run 2", out)
        self.assertIn("Transitions: run 2 to run 3", out)
        self.assertNotIn("Transitions: run 1 to run 3", out)

    def test_absent_letter_transition(self):
        run1 = receipt({KEY_A: task(rc=0, patch_bytes=0)})
        run2 = receipt({KEY_A: task(rc=0, patch_bytes=0),
                        KEY_B: task(rc=0, patch_bytes=0)})
        _, out, _ = self.run_readout([run1, run2])
        self.assertIn("absent to EMPTY", self.row_line(out, "B", after="Transitions"))

    def test_patch_spec_applies_to_named_run_only(self):
        run = receipt({KEY_A: task(patch_bytes=300, gate_dict=gate("PATCH"))})
        _, out, _ = self.run_readout(
            [run, run], patches={"2:A": diff("src/app.js", added=["// note"])}
        )
        self.assertIn("PATCH unjudged", self.row_line(out, "A", after="Run 1"))
        self.assertIn("PATCH junk", self.row_line(out, "A", after="Run 2"))
        self.assertIn("PATCH unjudged to PATCH junk", out)


class PrivacyAndInputTests(ReadoutCase):
    """Keys never print, unknown keys warn by count, bad input exits cleanly."""

    def test_no_task_key_ever_appears_in_output(self):
        tasks = {
            KEY_A: task(rc=1, log_tail=f"failed on {KEY_A}", gate_dict={
                "environment_type": KEY_B,
                "agent_type": KEY_C,
                "rejections": 1,
                "outcome": KEY_D,
            }),
            KEY_B: task(patch_bytes=100, gate_dict=gate("PATCH")),
            "FAKEKEY-UNKNOWN-3t3t": task(rc=0, patch_bytes=0),
        }
        value = receipt(tasks)
        value["steps"] = {KEY_E: {"ok": False, "sec": 1.0, "error": KEY_F}}
        labels_path = self.write_json("labels.json", LABELS)
        # Even filenames carrying a key mustn't reach the output.
        receipt_path = self.write_json(f"{KEY_A}.json", value)
        patch_path = self.write(f"{KEY_B}.diff", diff("src/app.js", added=["return 1;"]))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = readout.main(
                ["--labels", labels_path, "--patch", f"B={patch_path}", receipt_path],
                out=out,
            )
        self.assertEqual(code, 0)
        combined = out.getvalue() + err.getvalue()
        for key in ALL_KEYS + ["FAKEKEY-UNKNOWN-3t3t"]:
            self.assertNotIn(key, combined)

    def test_unknown_keys_marked_and_warned_by_count(self):
        tasks = {
            KEY_A: task(rc=0, patch_bytes=0),
            "FAKEKEY-UNKNOWN-1": task(rc=0, patch_bytes=0),
            "FAKEKEY-UNKNOWN-2": task(rc=1),
        }
        code, out, _ = self.run_readout([receipt(tasks)])
        self.assertEqual(code, 0)
        self.assertIn("2 task(s) in this receipt aren't in labels.json", out)
        self.assertEqual(out.count("\n?  "), 2)

    def test_invalid_label_values_are_unknown_and_not_printed(self):
        labels = {KEY_A: "Z", KEY_B: ["A"], KEY_C: KEY_D}
        tasks = {key: task(rc=0, patch_bytes=0) for key in (KEY_A, KEY_B, KEY_C)}
        code, out, err = self.run_readout([receipt(tasks)], labels=labels)
        self.assertEqual(code, 0, err)
        self.assertIn("3 task(s)", out)
        self.assertNotIn(KEY_D, out)

    def test_duplicate_letter_warns_and_blocks_transition(self):
        labels = {KEY_A: "A", KEY_B: "A"}
        run = receipt({KEY_A: task(rc=0, patch_bytes=0), KEY_B: task(rc=0, patch_bytes=0)})
        _, out, _ = self.run_readout([run, run], labels=labels)
        self.assertIn("label more than one task", out)
        self.assertIn("can't tell", out)

    def test_marker_and_multi_action_lines(self):
        tasks = {KEY_A: task(gate_dict=gate("CLEAN_SUBMIT_EMPTY", rejections=1))}
        _, out, _ = self.run_readout([receipt(tasks)])
        self.assertIn("Refused-submit marker: the gate.rejections count", out)
        self.assertIn("Multi-action steps holding a refused submit: NOT OPENED", out)
        self.assertIn("Comment-only rejections: NOT OPENED", out)
        self.assertIn("Passes: NOT OPENED", out)

    def test_patch_shorthand_rejected_with_two_receipts(self):
        run = receipt({KEY_A: task(patch_bytes=100, gate_dict=gate("PATCH"))})
        labels_path = self.write_json("labels.json", LABELS)
        r1 = self.write_json("r1.json", run)
        r2 = self.write_json("r2.json", run)
        patch_path = self.write("p.diff", diff("src/app.js", added=["return 1;"]))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = readout.main(
                ["--labels", labels_path, "--patch", f"A={patch_path}", r1, r2], out=out
            )
        self.assertEqual(code, 2)
        self.assertIn("RUN:LETTER=PATH", err.getvalue())

    def test_unreadable_patch_file_is_unjudged_not_a_crash(self):
        tasks = {KEY_A: task(patch_bytes=100, gate_dict=gate("PATCH"))}
        code, out, _ = self.run_readout([receipt(tasks)], patches={"A": None})
        self.assertEqual(code, 0)
        self.assertIn("PATCH unjudged", self.row_line(out, "A"))
        self.assertIn("couldn't be read", self.row_line(out, "A"))

    def test_bad_inputs_exit_2_without_echoing_keys(self):
        labels_path = self.write("labels.json", "{not json " + KEY_A)
        receipt_path = self.write_json("r.json", receipt({}))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = readout.main(["--labels", labels_path, receipt_path], out=out)
        self.assertEqual(code, 2)
        self.assertNotIn(KEY_A, err.getvalue())

        good_labels = self.write_json("good-labels.json", LABELS)
        with contextlib.redirect_stderr(err):
            code = readout.main(
                ["--labels", good_labels, str(self.dir / "nope.json")], out=out
            )
        self.assertEqual(code, 2)

        no_tasks = self.write_json("no-tasks.json", {"total_min": 1.0})
        with contextlib.redirect_stderr(err):
            code = readout.main(["--labels", good_labels, no_tasks], out=out)
        self.assertEqual(code, 2)
        self.assertIn("no tasks object", err.getvalue())


if __name__ == "__main__":
    unittest.main()
