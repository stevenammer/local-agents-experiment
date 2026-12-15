#!/usr/bin/env python3
"""Offline tests for kernel_metadata_gen.py."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import kernel_metadata_gen as kmg

MINIMAL = {"id": "someuser/batch-run-1", "title": "Batch Run 1",
           "code_file": "run_batch.py"}


def spec(**overrides):
    merged = dict(MINIMAL)
    merged.update(overrides)
    return merged


class GenerateTests(unittest.TestCase):
    def test_minimal_defaults_are_batch_safe(self):
        metadata, warnings = kmg.generate(MINIMAL)
        self.assertEqual(warnings, [])
        self.assertEqual(metadata["kernel_type"], "script")
        self.assertEqual(metadata["language"], "python")
        self.assertIs(metadata["is_private"], True)
        self.assertIs(metadata["enable_gpu"], False)
        self.assertIs(metadata["enable_internet"], False)
        self.assertEqual(metadata["machine_shape"], "")
        self.assertEqual(metadata["dataset_sources"], [])
        for key in kmg.REQUIRED_KEYS:
            self.assertIn(key, metadata)

    def test_accelerator_fills_machine_shape_and_enables_gpu(self):
        metadata, warnings = kmg.generate(
            spec(accelerator="NvidiaTeslaT4",
                 dataset_sources=["someuser/my-dataset"]))
        self.assertEqual(metadata["machine_shape"], "NvidiaTeslaT4")
        self.assertIs(metadata["enable_gpu"], True)
        self.assertEqual(metadata["dataset_sources"],
                         ["someuser/my-dataset"])
        self.assertEqual(warnings, [])

    def test_machine_shape_input_and_agreement(self):
        metadata, _ = kmg.generate(spec(machine_shape="NvidiaL4"))
        self.assertEqual(metadata["machine_shape"], "NvidiaL4")
        with self.assertRaises(ValueError):
            kmg.generate(spec(accelerator="NvidiaL4",
                              machine_shape="NvidiaTeslaT4"))

    def test_accelerator_with_gpu_off_is_error(self):
        with self.assertRaises(ValueError):
            kmg.generate(spec(accelerator="NvidiaL4",
                              enable_gpu=False))

    def test_unknown_accelerator_warns_not_errors(self):
        metadata, warnings = kmg.generate(
            spec(accelerator="NvidiaFuture9000"))
        self.assertEqual(metadata["machine_shape"],
                         "NvidiaFuture9000")
        self.assertTrue(any("not in the known list" in w
                            for w in warnings))

    def test_gpu_without_accelerator_warns(self):
        _, warnings = kmg.generate(spec(enable_gpu=True))
        self.assertTrue(any("default GPU" in w for w in warnings))

    def test_string_booleans_accepted(self):
        metadata, _ = kmg.generate(spec(is_private="false",
                                        enable_internet="true"))
        self.assertIs(metadata["is_private"], False)
        self.assertIs(metadata["enable_internet"], True)
        with self.assertRaises(ValueError):
            kmg.generate(spec(is_private="yes"))

    def test_required_and_shape_errors_all_reported(self):
        with self.assertRaises(ValueError) as caught:
            kmg.generate({"id": "NoSlash", "code_file": "x.txt",
                          "enable_gpus": True})
        text = str(caught.exception)
        self.assertIn("unknown input keys: enable_gpus", text)
        self.assertIn("id must look like", text)
        self.assertIn("title must be", text)
        self.assertIn("should end with .py", text)

    def test_notebook_needs_ipynb(self):
        metadata, _ = kmg.generate(spec(kernel_type="notebook",
                                        code_file="run.ipynb"))
        self.assertEqual(metadata["kernel_type"], "notebook")
        with self.assertRaises(ValueError):
            kmg.generate(spec(kernel_type="notebook"))

    def test_code_file_cannot_escape_folder(self):
        with self.assertRaises(ValueError):
            kmg.generate(spec(code_file="../run_batch.py"))

    def test_dataset_source_shape_and_dedupe(self):
        with self.assertRaises(ValueError):
            kmg.generate(spec(dataset_sources=["just-a-slug"]))
        metadata, warnings = kmg.generate(spec(
            dataset_sources=["u/d", "u/d", "u/e"]))
        self.assertEqual(metadata["dataset_sources"], ["u/d", "u/e"])
        self.assertTrue(any("duplicate" in w for w in warnings))

    def test_title_slug_mismatch_warns(self):
        _, warnings = kmg.generate(spec(title="Something Else"))
        self.assertTrue(any("slugifies" in w for w in warnings))


class ValidateTests(unittest.TestCase):
    def test_generated_metadata_validates_clean(self):
        metadata, _ = kmg.generate(
            spec(accelerator="NvidiaTeslaT4"))
        self.assertEqual(kmg.validate(metadata), [])

    def test_missing_keys_reported(self):
        problems = kmg.validate({"id": "u/k"})
        self.assertTrue(any("missing required key: title" in p
                            for p in problems))

    def test_docs_example_shape(self):
        # The cheatsheet's docs example, string booleans and all.
        example = {
            "id": "timoboz/my-awesome-kernel", "id_no": 12345,
            "title": "My Awesome Kernel",
            "code_file": "my-awesome-kernel.ipynb",
            "language": "python", "kernel_type": "notebook",
            "is_private": "false", "enable_gpu": "false",
            "enable_internet": "false", "machine_shape": "",
            "dataset_sources": ["timoboz/my-awesome-dataset"],
            "competition_sources": [], "kernel_sources": [],
            "model_sources": [],
        }
        self.assertEqual(kmg.validate(example), [])


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = kmg.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_generate_to_stdout_and_file_then_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "batch.json"
            source.write_text(json.dumps(
                spec(accelerator="NvidiaTeslaT4")), encoding="utf-8")
            code, out, _ = self.run_main([str(source)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["machine_shape"],
                             "NvidiaTeslaT4")
            target = Path(tmp) / "kernel-metadata.json"
            code, _, _ = self.run_main([str(source), "-o",
                                        str(target)])
            self.assertEqual(code, 0)
            code, out, _ = self.run_main(["--check", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("ok", out)

    def test_check_bad_file_exit_1_and_bad_input_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text('{"id": "u/k"}', encoding="utf-8")
            code, out, _ = self.run_main(["--check", str(bad)])
            self.assertEqual(code, 1)
            self.assertIn("missing required key", out)
            code, _, err = self.run_main([str(bad)])
            self.assertEqual(code, 2)
            self.assertIn("error:", err)
            code, _, _ = self.run_main([str(Path(tmp) / "nope.json")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
