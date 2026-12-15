#!/usr/bin/env python3
"""Tests for meter_v3.py, v3.1. Run: python3 -m unittest test_meter_v3 -v

The same command must pass with the real ratios_checked.json beside
meter_v3.py and without it, because the built-in table now carries
the same two Haiku 5.5 tier names as that file. To check both ways,
copy meter_v3.py and this file into a fresh folder and run the
command there, then copy ratios_checked.json in beside them and run
it again. The v3.1 tests at the end of PerModelRatiosTest cover the
tier entries directly, with synthetic tables, so they don't depend
on which ratios source the default load picked.

Every fixture is synthetic jsonl written by this file into a temporary
directory shaped like ~/.claude/projects: root/<project>/<session>.jsonl
plus root/<project>/<session>/subagents/**/*.jsonl. A copy of the version 1
algorithm is kept here as a reference so each fixture can prove the four
v1 totals, the call count, the file count and the grand total are
unchanged. The version 2 tests are kept with imports and the
version number adapted; new tests cover each per-model ratio class
and the unknown-model fallback. Python 3.10, standard library only.
"""

import glob
import json
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meter_v3

HERE = Path(__file__).resolve().parent
KEYS = meter_v3.KEYS

# Distinct ratios per token type, so a swapped mapping cannot pass by luck.
TEST_RATIOS = {
    "input_tokens": 1.0,
    "cache_creation_5m_input_tokens": 2.0,
    "cache_creation_1h_input_tokens": 3.0,
    "cache_creation_unsplit_input_tokens": 4.0,
    "cache_read_input_tokens": 0.5,
    "output_tokens": 10.0,
}


def meter_v1(session_id, root):
    """The version 1 algorithm from meter.py, unchanged except that the
    root is a parameter. This is the reference the v2 totals must match."""
    files = glob.glob(f"{root}/*/{session_id}.jsonl") + glob.glob(
        f"{root}/*/{session_id}/subagents/**/*.jsonl", recursive=True
    )
    per = {}
    for path in files:
        # A with block here is the one deliberate difference from v1, so
        # the test run stays free of unclosed-file warnings.
        with open(path, errors="ignore") as handle:
            for line in handle:
                try:
                    message = json.loads(line)["message"]
                    usage, message_id = message["usage"], message["id"]
                except (ValueError, KeyError, TypeError):
                    continue
                row = per.setdefault(message_id, dict.fromkeys(KEYS, 0))
                for key in KEYS:  # streamed duplicates: keep the largest seen
                    row[key] = max(row[key], usage.get(key) or 0)
    out = {key: sum(row[key] for row in per.values()) for key in KEYS}
    out.update(calls=len(per), files=len(files), total=sum(out[key] for key in KEYS))
    return out


def usage(input_tokens=0, cache_write=0, cache_read=0, output=0, split=None):
    """Build a usage block. split is a (five_minute, one_hour) pair, a raw
    dict for odd cases, or None for no cache_creation block at all."""
    block = {
        "input_tokens": input_tokens,
        "cache_creation_input_tokens": cache_write,
        "cache_read_input_tokens": cache_read,
        "output_tokens": output,
    }
    if isinstance(split, tuple):
        block["cache_creation"] = {
            "ephemeral_5m_input_tokens": split[0],
            "ephemeral_1h_input_tokens": split[1],
        }
    elif split is not None:
        block["cache_creation"] = split
    return block


def line(message_id, usage_block, model="model-a"):
    message = {"id": message_id, "usage": usage_block}
    if model is not None:
        message["model"] = model
    return json.dumps({"type": "assistant", "message": message})


class MeterV3Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "projects"
        self.root.mkdir()

    def write(self, relative, lines):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def meter(self, session_id="sess-1", **kwargs):
        kwargs.setdefault("ratios", TEST_RATIOS)
        return meter_v3.meter(session_id, root=str(self.root), **kwargs)

    def assert_matches_v1(self, result, session_id="sess-1"):
        expected = meter_v1(session_id, str(self.root))
        for key in KEYS + ("calls", "files", "total"):
            self.assertEqual(result[key], expected[key], f"v1 field {key} changed")
        self.assertEqual(result["meter_version"], 3)

    def assert_split_adds_up(self, result):
        split = result["cache_write_split"]
        self.assertEqual(
            split["ephemeral_5m_input_tokens"]
            + split["ephemeral_1h_input_tokens"]
            + split["unsplit_input_tokens"],
            result["cache_creation_input_tokens"],
        )

    def test_duplicates_subagents_and_totals(self):
        # msg-1 streams twice: output grows, then a stale smaller copy
        # arrives last. The largest value per type must win, once.
        self.write("proj/sess-1.jsonl", [
            line("msg-1", usage(10, 100, 1000, 5, split=(100, 0))),
            line("msg-1", usage(10, 100, 1000, 40, split=(100, 0))),
            line("msg-1", usage(10, 100, 1000, 7, split=(100, 0))),
            line("msg-2", usage(20, 0, 1100, 30), model="model-b"),
        ])
        self.write("proj/sess-1/subagents/agent-1.jsonl", [
            line("msg-3", usage(5, 50, 0, 12, split=(0, 50)), model="model-b"),
        ])
        self.write("proj/sess-1/subagents/nested/agent-2.jsonl", [
            line("msg-4", usage(1, 10, 20, 3), model=None),
        ])
        # Another session and another project must not leak in.
        self.write("proj/sess-2.jsonl", [line("msg-x", usage(999, 999, 999, 999))])
        self.write("other/sess-1.jsonl", [line("msg-5", usage(2, 0, 0, 2))])

        result = self.meter()
        self.assert_matches_v1(result)
        self.assertEqual(result["calls"], 5)
        self.assertEqual(result["files"], 4)
        self.assertEqual(result["input_tokens"], 10 + 20 + 5 + 1 + 2)
        self.assertEqual(result["output_tokens"], 40 + 30 + 12 + 3 + 2)
        self.assertEqual(result["cache_write_split"], {
            "ephemeral_5m_input_tokens": 100,
            "ephemeral_1h_input_tokens": 50,
            "unsplit_input_tokens": 10,
        })
        self.assert_split_adds_up(result)

    def test_per_model_and_per_call(self):
        self.write("proj/sess-1.jsonl", [
            line("msg-2", usage(20, 0, 1100, 30), model="model-b"),
            line("msg-1", usage(10, 100, 1000, 40), model="model-a"),
            line("msg-3", usage(5, 50, 0, 12), model=None),
            # A duplicate with no model must not erase the known model,
            # and a later duplicate can supply a missing one.
            line("msg-1", usage(10, 100, 1000, 40), model=None),
            line("msg-3", usage(5, 50, 0, 12), model="model-a"),
            line("msg-4", usage(1, 0, 0, 1), model=""),
        ])
        result = self.meter()
        self.assert_matches_v1(result)

        self.assertEqual([row["message_id"] for row in result["per_call"]],
                         ["msg-1", "msg-2", "msg-3", "msg-4"])
        models = {row["message_id"]: row["model"] for row in result["per_call"]}
        self.assertEqual(models, {
            "msg-1": "model-a", "msg-2": "model-b",
            "msg-3": "model-a", "msg-4": "unknown",
        })

        per_model = result["per_model"]
        self.assertEqual(sorted(per_model), ["model-a", "model-b", "unknown"])
        self.assertEqual(per_model["model-a"]["calls"], 2)
        self.assertEqual(per_model["model-a"]["input_tokens"], 15)
        for key in KEYS + ("calls", "total"):
            self.assertEqual(sum(bucket[key] for bucket in per_model.values()),
                             result[key], f"per-model {key} does not add up")
        split_total = sum(
            sum(bucket["cache_write_split"].values())
            for bucket in per_model.values()
        )
        self.assertEqual(split_total, result["cache_creation_input_tokens"])

    def test_biggest_context_excludes_output(self):
        self.write("proj/sess-1.jsonl", [
            # Huge output, small context: must not win.
            line("msg-small", usage(10, 10, 10, 99999), model="model-a"),
            line("msg-big", usage(100, 200, 300, 1), model="model-b"),
            line("msg-mid", usage(0, 0, 599, 1), model="model-a"),
        ])
        result = self.meter()
        self.assert_matches_v1(result)
        self.assertEqual(result["biggest_context_tokens"], 600)
        self.assertEqual(result["biggest_context"], {
            "context_tokens": 600, "message_id": "msg-big", "model": "model-b",
        })
        self.assertEqual(result["per_model"]["model-a"]["biggest_context_tokens"], 599)
        self.assertEqual(result["per_model"]["model-b"]["biggest_context_tokens"], 600)

    def test_cost_units_from_ratio_table(self):
        self.write("proj/sess-1.jsonl", [
            line("msg-1", usage(10, 100, 1000, 5, split=(60, 40))),
            line("msg-2", usage(0, 10, 0, 0)),  # unsplit writes
        ])
        result = self.meter()
        expected = (
            10 * 1.0      # input
            + 60 * 2.0    # 5-minute writes
            + 40 * 3.0    # 1-hour writes
            + 10 * 4.0    # unsplit writes
            + 1000 * 0.5  # cache reads
            + 5 * 10.0    # output
        )
        self.assertEqual(result["cost_units"], expected)
        self.assertEqual(result["cost_units_label"], "proxy, not quota")
        detail = result["cost_units_detail"]
        self.assertEqual(detail["cache_creation_1h_input_tokens"]["tokens"], 40)
        self.assertEqual(detail["cache_creation_1h_input_tokens"]["units"], 120.0)
        per_model_units = sum(b["cost_units"] for b in result["per_model"].values())
        self.assertAlmostEqual(per_model_units, result["cost_units"], places=4)

    def test_split_edge_cases(self):
        self.write("proj/sess-1.jsonl", [
            # Split adds up to less than the write total: rest is unsplit.
            line("msg-partial", usage(0, 100, 0, 0, split=(30, 20))),
            # Only one split key present.
            line("msg-one-key", usage(0, 50, 0, 0,
                                      split={"ephemeral_5m_input_tokens": 50})),
            # Split contradicts the total: scaled down, total stays honest.
            line("msg-over", usage(0, 100, 0, 0, split=(150, 50))),
            # cache_creation present but empty, and not a dict at all.
            line("msg-empty", usage(0, 10, 0, 0, split={})),
            line("msg-junk", usage(0, 10, 0, 0, split="nope")),
            # The split comes from the duplicate with the largest write
            # count, not from an earlier partial stream line.
            line("msg-stream", usage(0, 40, 0, 0, split=(40, 0))),
            line("msg-stream", usage(0, 90, 0, 0, split=(0, 90))),
            # Same write count, split only on the second line: use it.
            line("msg-late-split", usage(0, 25, 0, 0)),
            line("msg-late-split", usage(0, 25, 0, 0, split=(25, 0))),
        ])
        result = self.meter()
        self.assert_matches_v1(result)
        self.assert_split_adds_up(result)
        rows = {row["message_id"]: row["cache_write_split"]
                for row in result["per_call"]}
        self.assertEqual(rows["msg-partial"], {
            "ephemeral_5m_input_tokens": 30,
            "ephemeral_1h_input_tokens": 20,
            "unsplit_input_tokens": 50,
        })
        self.assertEqual(rows["msg-one-key"]["ephemeral_5m_input_tokens"], 50)
        self.assertEqual(rows["msg-one-key"]["unsplit_input_tokens"], 0)
        self.assertEqual(rows["msg-over"], {
            "ephemeral_5m_input_tokens": 75,
            "ephemeral_1h_input_tokens": 25,
            "unsplit_input_tokens": 0,
        })
        self.assertEqual(rows["msg-empty"]["unsplit_input_tokens"], 10)
        self.assertEqual(rows["msg-junk"]["unsplit_input_tokens"], 10)
        self.assertEqual(rows["msg-stream"]["ephemeral_1h_input_tokens"], 90)
        self.assertEqual(rows["msg-stream"]["ephemeral_5m_input_tokens"], 0)
        self.assertEqual(rows["msg-late-split"]["ephemeral_5m_input_tokens"], 25)

    def test_missing_fields_and_malformed_lines(self):
        self.write("proj/sess-1.jsonl", [
            "this is not json",
            "",
            json.dumps(["a", "list", "is", "not", "a", "message"]),
            json.dumps({"no_message": True}),
            json.dumps({"message": "not a dict"}),
            json.dumps({"message": {"usage": usage(1, 1, 1, 1)}}),  # no id
            json.dumps({"message": {"id": "msg-no-usage"}}),
            json.dumps({"message": {"id": "msg-bad-usage", "usage": "nope"}}),
            # Usage with missing keys, nulls and junk values.
            json.dumps({"message": {"id": "msg-sparse", "usage": {
                "input_tokens": 7,
                "cache_read_input_tokens": None,
                "output_tokens": "lots",
            }}}),
            json.dumps({"message": {"id": "msg-negative", "usage": {
                "input_tokens": -5, "output_tokens": True,
            }}}),
            line("msg-good", usage(3, 4, 5, 6)),
        ])
        result = self.meter()
        # Version 1 also skips the no-id, no-usage and malformed lines.
        # It would crash on the junk values, so compare only the fields
        # where both are defined, against hand-counted numbers.
        self.assertEqual(result["calls"], 3)
        self.assertEqual(result["input_tokens"], 7 + 0 + 3)
        self.assertEqual(result["cache_creation_input_tokens"], 4)
        self.assertEqual(result["cache_read_input_tokens"], 5)
        self.assertEqual(result["output_tokens"], 6)
        self.assertEqual(result["cache_write_split"]["unsplit_input_tokens"], 4)
        self.assert_split_adds_up(result)

    def test_no_files_and_empty_file(self):
        result = self.meter("sess-missing")
        self.assertEqual(result["calls"], 0)
        self.assertEqual(result["files"], 0)
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["per_model"], {})
        self.assertEqual(result["per_call"], [])
        self.assertEqual(result["biggest_context_tokens"], 0)
        self.assertIsNone(result["biggest_context"])
        self.assertEqual(result["cost_units"], 0.0)
        self.assertEqual(result["cost_units_label"], "proxy, not quota")

        self.write("proj/sess-1.jsonl", [])
        result = self.meter()
        self.assert_matches_v1(result)
        self.assertEqual(result["files"], 1)
        self.assertEqual(result["calls"], 0)

    def test_unreadable_file_is_counted_not_fatal(self):
        self.write("proj/sess-1.jsonl", [line("msg-1", usage(1, 2, 3, 4))])
        # A directory where a subagent log should be cannot be opened.
        (self.root / "proj" / "sess-1" / "subagents" / "broken.jsonl").mkdir(
            parents=True)
        result = self.meter()
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["unreadable_files"], 1)
        self.assertEqual(result["total"], 10)

    def test_no_per_call_option(self):
        self.write("proj/sess-1.jsonl", [line("msg-1", usage(1, 2, 3, 4))])
        result = self.meter(include_per_call=False)
        self.assertNotIn("per_call", result)
        self.assert_matches_v1(result)

    def test_bad_session_id_is_a_clear_error(self):
        for bad in ("", "a/b", "a\\b", None, 42):
            with self.assertRaises(ValueError):
                meter_v3.meter(bad, root=str(self.root), ratios=TEST_RATIOS)

    def test_ratio_table_validation(self):
        self.write("proj/sess-1.jsonl", [line("msg-1", usage(1, 2, 3, 4))])
        missing = dict(TEST_RATIOS)
        del missing["output_tokens"]
        with self.assertRaises(ValueError):
            self.meter(ratios=missing)
        for bad_value in (-1, "five", None, True, float("inf")):
            bad = dict(TEST_RATIOS, output_tokens=bad_value)
            with self.assertRaises(ValueError, msg=f"ratio {bad_value!r} accepted"):
                self.meter(ratios=bad)
        with self.assertRaises(OSError):
            meter_v3.meter("sess-1", root=str(self.root),
                           ratios_path=str(self.root / "no-such-ratios.json"))
        broken = self.root / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            meter_v3.meter("sess-1", root=str(self.root),
                           ratios_path=str(broken))

    def test_builtin_checked_ratios_table(self):
        # Version 3 ships the checked table in code (a ratios file
        # next to the script overrides it), so check that table.
        raw = meter_v3.builtin_ratios()
        self.assertEqual(raw["label"], "proxy, not quota")
        for key in meter_v3.RATIO_KEYS:
            entry = raw["ratios"][key]
            self.assertIsInstance(entry["ratio"], (int, float), key)
            self.assertGreater(entry["ratio"], 0, key)
            self.assertTrue(entry["source"].strip(), key)
            self.assertTrue(entry["date"].strip(), key)
        # Checked 2026-12-14, except the unsplit assumption.
        for key in meter_v3.RATIO_KEYS:
            expected = key != "cache_creation_unsplit_input_tokens"
            self.assertIs(raw["ratios"][key]["verified"], expected, key)
        ratios = raw["ratios"]
        self.assertEqual(ratios["input_tokens"]["ratio"], 1.0)
        self.assertEqual(ratios["cache_read_input_tokens"]["ratio"], 0.1)
        self.assertEqual(ratios["cache_creation_5m_input_tokens"]["ratio"], 1.25)
        self.assertEqual(ratios["cache_creation_1h_input_tokens"]["ratio"], 2.0)
        self.assertEqual(ratios["output_tokens"]["ratio"], 5.0)
        # Per-model cache-read classes from ratios_checked.json.
        models = raw["models"]
        for name in ("Claude Sonnet 5.5", "Claude Opus 5.5"):
            self.assertEqual(models[name]["cache_read_multiplier"], 0.05, name)
        for name in ("Claude Fable 5.1", "Claude Fable 5.2",
                     "Claude Mythos 5.1", "Claude Mythos 5.2"):
            self.assertEqual(models[name]["cache_read_multiplier"], 0.025, name)
        for name in ("Claude Fable 5", "Claude Mythos 5", "Claude Sonnet 5",
                     "Claude Opus 5", "Claude Haiku 4.5"):
            self.assertEqual(models[name]["cache_read_multiplier"], 0.1, name)
        # v3.1: the built-in table carries both Haiku 5.5 tier
        # names, as ratios_checked.json does, and no plain entry.
        self.assertNotIn("Claude Haiku 5.5", models)
        for name in ("Claude Haiku 5.5 (prompts over 100,000 tokens)",
                     "Claude Haiku 5.5 (prompts up to 100,000 tokens)"):
            self.assertEqual(models[name]["cache_read_multiplier"], 0.1, name)
        for name, entry in models.items():
            self.assertEqual(entry["output_ratio"], 5.0, name)
            self.assertEqual(entry["cache_creation_5m_multiplier"], 1.25, name)
            self.assertEqual(entry["cache_creation_1h_multiplier"], 2.0, name)
            self.assertIs(entry["verified"], True, name)

    def test_default_ratios_load_without_a_file(self):
        # No ratios argument and no ratios file next to the script in
        # this directory: the built-in checked table must be used.
        self.write("proj/sess-1.jsonl", [
            line("msg-1", usage(10, 100, 1000, 5, split=(100, 0))),
        ])
        result = meter_v3.meter("sess-1", root=str(self.root))
        self.assert_matches_v1(result)
        self.assertFalse(result["ratios_all_verified"])
        detail = result["cost_units_detail"]["input_tokens"]
        self.assertTrue(detail["source"])
        self.assertTrue(detail["date"])
        self.assertIs(detail["verified"], True)
        expected = sum(
            entry["units"] for entry in result["cost_units_detail"].values())
        self.assertAlmostEqual(result["cost_units"], expected, places=4)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = meter_v3.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_cli(self):
        self.write("proj/sess-1.jsonl", [
            line("msg-1", usage(10, 100, 1000, 5, split=(100, 0)),
                 model="claude-sonnet-5-5"),
        ])
        self.write("proj/sess-1/subagents/agent-1.jsonl", [
            line("msg-2", usage(1, 0, 0, 2), model="model-b"),
        ])
        code, stdout, stderr = self.run_cli(
            ["--root", str(self.root), "sess-1", "sess-missing"])
        self.assertEqual(code, 0, stderr)
        rows = [json.loads(text) for text in stdout.splitlines()]
        self.assertEqual([row["session"] for row in rows],
                         ["sess-1", "sess-missing"])
        self.assertEqual(rows[0]["meter_version"], 3)
        self.assertEqual(rows[0]["calls"], 2)
        self.assertEqual(rows[0]["cost_units_label"], "proxy, not quota")
        self.assertEqual(rows[0]["ratios_fallback_models"], ["model-b"])
        expected = meter_v1("sess-1", str(self.root))
        for key in KEYS + ("calls", "files", "total"):
            self.assertEqual(rows[0][key], expected[key])

        code, stdout, stderr = self.run_cli(
            ["--no-per-call", "--root", str(self.root), "sess-1"])
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("per_call", json.loads(stdout))

        code, stdout, stderr = self.run_cli(
            ["--root", str(self.root), "--ratios",
             str(self.root / "nope.json"), "sess-1"])
        self.assertEqual(code, 2)
        self.assertIn("ratios", stderr)
        self.assertEqual(stdout, "")

    def test_no_em_or_en_dashes_in_human_text(self):
        for name in ("meter_v3.py", "test_meter_v3.py"):
            text = (HERE / name).read_text(encoding="utf-8")
            self.assertNotIn(chr(8212), text, f"em dash in {name}")
            self.assertNotIn(chr(8211), text, f"en dash in {name}")


class PerModelRatiosTest(unittest.TestCase):
    """New in version 3: per-model cache-read ratios and fallback.

    Every case uses the default checked table (no ratios argument)
    and one call with 1000 cache-read tokens, so the cache-read units
    are 1000 times the model multiplier and nothing else is priced.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "projects"
        self.root.mkdir()

    def meter_one(self, model, usage_block=None):
        path = self.root / "proj" / "sess-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        block = usage_block if usage_block is not None else usage(0, 0, 1000, 0)
        path.write_text(line("msg-1", block, model=model) + "\n",
                        encoding="utf-8")
        return meter_v3.meter("sess-1", root=str(self.root))

    def assert_cache_read(self, model, multiplier, matched):
        result = self.meter_one(model)
        bucket = result["per_model"][model or "unknown"]
        self.assertEqual(bucket["ratios_matched_model"], matched, model)
        if matched is None:
            self.assertEqual(bucket["ratios_matched_models"], [], model)
        else:
            self.assertEqual(bucket["ratios_matched_models"][0], matched,
                             model)
        self.assertEqual(bucket["ratios_fallback"], matched is None, model)
        self.assertEqual(result["cost_units"], 1000 * multiplier, model)
        detail = bucket["cost_units_detail"]["cache_read_input_tokens"]
        self.assertEqual(detail["ratio"], multiplier, model)
        self.assertEqual(detail["units"], 1000 * multiplier, model)
        return result

    def test_cache_read_005_class(self):
        # Sonnet 5.5 and Opus 5.5 read cache at 0.05x input.
        self.assert_cache_read("claude-sonnet-5-5", 0.05, "Claude Sonnet 5.5")
        self.assert_cache_read("claude-opus-5-5", 0.05, "Claude Opus 5.5")
        self.assert_cache_read("Claude Sonnet 5.5", 0.05, "Claude Sonnet 5.5")

    def test_cache_read_0025_class(self):
        # Fable and Mythos 5.1 and 5.2 read cache at 0.025x input.
        for model, matched in (
                ("claude-fable-5-1", "Claude Fable 5.1"),
                ("claude-fable-5-2", "Claude Fable 5.2"),
                ("claude-mythos-5-1", "Claude Mythos 5.1"),
                ("claude-mythos-5-2", "Claude Mythos 5.2")):
            self.assert_cache_read(model, 0.025, matched)

    def test_cache_read_01_class(self):
        # Most other listed models, including Fable 5 and Mythos 5
        # (the cheap reads start at 5.1), read cache at 0.1x input.
        for model, matched in (
                ("claude-fable-5", "Claude Fable 5"),
                ("claude-mythos-5", "Claude Mythos 5"),
                ("claude-sonnet-5", "Claude Sonnet 5"),
                ("claude-opus-5", "Claude Opus 5"),
                ("claude-haiku-4-5", "Claude Haiku 4.5"),
                # Haiku 5.5 is listed as two prompt-length tiers
                # with the same ratios. The reported match is the
                # first tier name in sorted order, and the full
                # tier list is checked in the v3.1 tests below.
                ("claude-haiku-5-5",
                 "Claude Haiku 5.5 (prompts over 100,000 tokens)")):
            self.assert_cache_read(model, 0.1, matched)

    def test_dated_model_id_matches(self):
        self.assert_cache_read("claude-sonnet-4-5-20250929", 0.1,
                               "Claude Sonnet 4.5")
        self.assert_cache_read("claude-opus-5-5-20261201", 0.05,
                               "Claude Opus 5.5")

    def test_unknown_model_falls_back_and_is_flagged(self):
        result = self.assert_cache_read("claude-sonnet-9-9", 0.1, None)
        self.assertEqual(result["ratios_fallback_models"],
                         ["claude-sonnet-9-9"])
        result = self.assert_cache_read("some-other-model", 0.1, None)
        self.assertEqual(result["ratios_fallback_models"],
                         ["some-other-model"])
        # No model name at all groups under unknown and falls back.
        result = self.meter_one(None)
        self.assertEqual(result["ratios_fallback_models"], ["unknown"])
        self.assertTrue(result["per_model"]["unknown"]["ratios_fallback"])
        self.assertEqual(result["cost_units"], 100.0)

    def test_full_price_for_one_model(self):
        # Fable 5.1: input 10 x 1, 5m writes 60 x 1.25, 1h writes
        # 40 x 2, unsplit writes 10 x 1.25, reads 1000 x 0.025,
        # output 5 x 5. Total 10 + 75 + 80 + 12.5 + 25 + 25 = 227.5.
        path = self.root / "proj" / "sess-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([
            line("msg-1", usage(10, 100, 1000, 5, split=(60, 40)),
                 model="claude-fable-5-1"),
            line("msg-2", usage(0, 10, 0, 0), model="claude-fable-5-1"),
        ]) + "\n", encoding="utf-8")
        result = meter_v3.meter("sess-1", root=str(self.root))
        self.assertEqual(result["cost_units"], 227.5)
        self.assertEqual(result["ratios_fallback_models"], [])
        detail = result["cost_units_detail"]
        self.assertEqual(detail["output_tokens"]["ratio"], 5.0)
        self.assertEqual(detail["cache_creation_5m_input_tokens"]["ratio"], 1.25)
        self.assertEqual(detail["cache_creation_1h_input_tokens"]["ratio"], 2.0)
        self.assertIs(
            detail["cache_creation_unsplit_input_tokens"]["verified"], False)

    def test_mixed_models_detail_varies(self):
        # 1000 reads at 0.05 plus 1000 reads at 0.025 is 75 units.
        # The aggregate cache-read ratio is the effective 75/2000.
        path = self.root / "proj" / "sess-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([
            line("msg-1", usage(0, 0, 1000, 0), model="claude-sonnet-5-5"),
            line("msg-2", usage(0, 0, 1000, 0), model="claude-fable-5-1"),
            line("msg-3", usage(0, 0, 1000, 0), model="mystery"),
        ]) + "\n", encoding="utf-8")
        result = meter_v3.meter("sess-1", root=str(self.root))
        # Mystery falls back to 0.1, so 50 + 25 + 100 = 175.
        self.assertEqual(result["cost_units"], 175.0)
        self.assertEqual(result["ratios_fallback_models"], ["mystery"])
        detail = result["cost_units_detail"]["cache_read_input_tokens"]
        self.assertEqual(detail["tokens"], 3000)
        self.assertEqual(detail["units"], 175.0)
        self.assertTrue(detail["ratio_varies_by_model"])
        self.assertAlmostEqual(detail["ratio"], 175.0 / 3000, places=6)
        per_model_units = sum(b["cost_units"]
                              for b in result["per_model"].values())
        self.assertAlmostEqual(per_model_units, result["cost_units"], places=4)

    def test_ratios_file_with_models_section(self):
        # A ratios_checked.json shaped file overrides the built-in
        # table, including its per-model section.
        table = meter_v3.builtin_ratios()
        table["models"]["Claude Sonnet 5.5"]["cache_read_multiplier"] = 0.5
        ratios_path = self.root / "ratios_checked.json"
        ratios_path.write_text(json.dumps(table), encoding="utf-8")
        path = self.root / "proj" / "sess-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            line("msg-1", usage(0, 0, 1000, 0),
                 model="claude-sonnet-5-5") + "\n", encoding="utf-8")
        result = meter_v3.meter("sess-1", root=str(self.root),
                                ratios_path=str(ratios_path))
        self.assertEqual(result["cost_units"], 500.0)

    def test_bad_models_section_is_a_clear_error(self):
        table = meter_v3.builtin_ratios()
        del table["models"]["Claude Sonnet 5.5"]["cache_read_multiplier"]
        with self.assertRaises(ValueError):
            meter_v3.meter("sess-1", root=str(self.root), ratios=table)
        table = meter_v3.builtin_ratios()
        table["models"]["Claude Sonnet 5.5"]["output_ratio"] = -1
        with self.assertRaises(ValueError):
            meter_v3.meter("sess-1", root=str(self.root), ratios=table)
        table = meter_v3.builtin_ratios()
        table["models"] = ["not", "an", "object"]
        with self.assertRaises(ValueError):
            meter_v3.meter("sess-1", root=str(self.root), ratios=table)

    def test_flat_ratios_flag_every_model_as_fallback(self):
        # The old flat table has no models section, so pricing uses
        # the default set and says so, instead of pretending a match.
        result = self.meter_one("claude-sonnet-5-5")
        self.assertEqual(result["ratios_fallback_models"], [])
        path = self.root / "proj" / "sess-1.jsonl"
        flat = meter_v3.meter("sess-1", root=str(self.root),
                              ratios=TEST_RATIOS)
        self.assertEqual(flat["ratios_fallback_models"],
                         ["claude-sonnet-5-5"])
        self.assertEqual(flat["cost_units"], 1000 * TEST_RATIOS[
            "cache_read_input_tokens"])
        self.assertTrue(path.exists())

    # v3.1: two tier entries for one model family. The real
    # ratios_checked.json names Haiku 5.5 twice, once per
    # prompt-length price tier, with identical multipliers. These
    # tests build that shape by hand so they pass whether or not
    # the real file sits beside the module.
    TIER_NAMES = [
        "Claude Haiku 5.5 (prompts over 100,000 tokens)",
        "Claude Haiku 5.5 (prompts up to 100,000 tokens)",
    ]

    def tier_table(self, reverse=False):
        table = meter_v3.builtin_ratios()
        entries = {name: table["models"].pop(name)
                   for name in self.TIER_NAMES}
        names = list(reversed(self.TIER_NAMES)) if reverse else self.TIER_NAMES
        for name in names:
            table["models"][name] = entries[name]
        return table

    def meter_haiku(self, table):
        path = self.root / "proj" / "sess-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            line("msg-1", usage(0, 0, 1000, 0),
                 model="claude-haiku-5-5") + "\n", encoding="utf-8")
        return meter_v3.meter("sess-1", root=str(self.root), ratios=table)

    def test_haiku_tiers_report_both_names_and_do_not_fail(self):
        result = self.meter_haiku(self.tier_table())
        bucket = result["per_model"]["claude-haiku-5-5"]
        self.assertFalse(bucket["ratios_fallback"])
        self.assertEqual(result["ratios_fallback_models"], [])
        # Both tier names are reported, sorted; the single-name
        # field is the first of them, a stable representative.
        self.assertEqual(bucket["ratios_matched_models"], self.TIER_NAMES)
        self.assertEqual(bucket["ratios_matched_model"], self.TIER_NAMES[0])
        # 1000 cache reads at the shared 0.1 multiplier.
        self.assertEqual(result["cost_units"], 100.0)

    def test_haiku_tier_match_does_not_depend_on_entry_order(self):
        # The old code let the last tier entry win, so flipping the
        # file order flipped the reported name. It mustn't now.
        forward = self.meter_haiku(self.tier_table())
        backward = self.meter_haiku(self.tier_table(reverse=True))
        for result in (forward, backward):
            bucket = result["per_model"]["claude-haiku-5-5"]
            self.assertEqual(bucket["ratios_matched_models"],
                             self.TIER_NAMES)
            self.assertEqual(bucket["ratios_matched_model"],
                             self.TIER_NAMES[0])
            self.assertEqual(result["cost_units"], 100.0)

    def test_haiku_tiers_via_default_table(self):
        # No ratios argument: the built-in table and the real
        # ratios_checked.json now agree on the tier names, so this
        # passes with the file beside the module and without it.
        result = self.meter_one("claude-haiku-5-5")
        bucket = result["per_model"]["claude-haiku-5-5"]
        self.assertEqual(bucket["ratios_matched_models"], self.TIER_NAMES)
        self.assertEqual(bucket["ratios_matched_model"], self.TIER_NAMES[0])
        self.assertFalse(bucket["ratios_fallback"])
        self.assertEqual(result["cost_units"], 100.0)

    def test_tiers_with_different_ratios_still_raise(self):
        # Merging is only safe while the tiers agree. If a future
        # table gives them different multipliers, the matcher can't
        # tell which tier a log id meant, so it must say so loudly
        # instead of picking one.
        table = self.tier_table()
        table["models"][self.TIER_NAMES[1]]["cache_read_multiplier"] = 0.2
        with self.assertRaises(ValueError):
            self.meter_haiku(table)

    def test_single_match_reports_a_one_name_list(self):
        result = self.meter_one("claude-sonnet-5-5")
        bucket = result["per_model"]["claude-sonnet-5-5"]
        self.assertEqual(bucket["ratios_matched_models"],
                         ["Claude Sonnet 5.5"])
        self.assertEqual(bucket["ratios_matched_model"],
                         "Claude Sonnet 5.5")


if __name__ == "__main__":
    unittest.main()
