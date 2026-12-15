#!/usr/bin/env python3
"""Offline tests for kaggle_poller.py. No network, no real sleep."""

import contextlib
import io
import unittest

import kaggle_poller as kp


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def scripted(outputs):
    """Runner returning each output in turn, then repeating last.

    A string output means (0, string, ""). A tuple is passed
    through. An exception instance is raised.
    """
    calls = []

    def runner(argv):
        calls.append(list(argv))
        item = outputs[min(len(calls) - 1, len(outputs) - 1)]
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, str):
            return 0, item, ""
        return item

    runner.calls = calls
    return runner


def run_poll(outputs, interval=10.0, max_wait=100.0):
    clock = FakeClock()
    runner = scripted(outputs)
    result = kp.poll("user/kernel", runner=runner, interval=interval,
                     max_wait=max_wait, sleep=clock.sleep, clock=clock)
    return result, runner, clock


class ParseStatusTests(unittest.TestCase):
    def test_plain_tokens(self):
        for token in kp.KNOWN:
            self.assertEqual(kp.parse_status(token), token)

    def test_prefixed_and_chatter(self):
        self.assertEqual(
            kp.parse_status("status: KernelWorkerStatus.COMPLETE\n"),
            "COMPLETE")
        self.assertEqual(kp.parse_status("running"), "RUNNING")

    def test_last_token_wins(self):
        self.assertEqual(
            kp.parse_status("was RUNNING\nnow ERROR"), "ERROR")

    def test_unknown_and_empty(self):
        self.assertIsNone(kp.parse_status("KernelWorkerStatus.WAT"))
        self.assertIsNone(kp.parse_status(""))
        self.assertIsNone(kp.parse_status(None))

    def test_no_partial_word_match(self):
        self.assertIsNone(kp.parse_status("COMPLETELY_DONE"))


class PollTests(unittest.TestCase):
    def test_complete_after_running_and_queued(self):
        result, runner, clock = run_poll(
            ["QUEUED", "RUNNING", "COMPLETE"])
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(result["polls"], 3)
        self.assertEqual(result["elapsed"], 20.0)
        self.assertEqual(runner.calls[0],
                         ["kaggle", "kernels", "status", "user/kernel"])

    def test_error_and_cancel_are_terminal(self):
        for token in ("ERROR", "CANCEL_ACKNOWLEDGED"):
            result, _, _ = run_poll(["RUNNING", token, "COMPLETE"])
            self.assertEqual(result["status"], token)
            self.assertEqual(result["polls"], 2)

    def test_cancel_requested_keeps_polling(self):
        result, _, _ = run_poll(["CANCEL_REQUESTED", "CANCEL_ACKNOWLEDGED"])
        self.assertEqual(result["status"], "CANCEL_ACKNOWLEDGED")

    def test_timeout_reports_last_status(self):
        result, _, clock = run_poll(["RUNNING"], interval=10,
                                    max_wait=25)
        self.assertEqual(result["status"], "TIMEOUT")
        self.assertEqual(result["last_status"], "RUNNING")
        self.assertLessEqual(clock.now, 25)

    def test_unknown_until_max_wait(self):
        result, _, _ = run_poll(["SOME_NEW_STATE"], interval=10,
                                max_wait=20)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["last_status"])
        self.assertIn("SOME_NEW_STATE", result["raw"])

    def test_unknown_then_known_recovers(self):
        result, _, _ = run_poll(["???", "RUNNING", "COMPLETE"])
        self.assertEqual(result["status"], "COMPLETE")

    def test_zero_max_wait_polls_once(self):
        result, runner, _ = run_poll(["RUNNING"], max_wait=0)
        self.assertEqual(result["status"], "TIMEOUT")
        self.assertEqual(len(runner.calls), 1)
        result, _, _ = run_poll(["COMPLETE"], max_wait=0)
        self.assertEqual(result["status"], "COMPLETE")

    def test_cli_failures_stop_after_limit(self):
        result, runner, _ = run_poll([(1, "", "no such kernel")])
        self.assertEqual(result["status"], "CLI_ERROR")
        self.assertEqual(len(runner.calls),
                         kp.MAX_CONSECUTIVE_FAILURES)
        self.assertIn("no such kernel", result["raw"])

    def test_transient_cli_failure_recovers(self):
        result, _, _ = run_poll(
            [(1, "", "429"), "RUNNING", (1, "", "429"), "COMPLETE"])
        self.assertEqual(result["status"], "COMPLETE")

    def test_missing_binary_is_cli_error(self):
        result, _, _ = run_poll([FileNotFoundError("kaggle")])
        self.assertEqual(result["status"], "CLI_ERROR")

    def test_string_returning_runner(self):
        clock = FakeClock()
        result = kp.poll("u/k", runner=lambda argv: "COMPLETE",
                         sleep=clock.sleep, clock=clock)
        self.assertEqual(result["status"], "COMPLETE")

    def test_bad_interval_rejected(self):
        with self.assertRaises(ValueError):
            kp.poll("u/k", runner=scripted(["COMPLETE"]), interval=0)


class MainTests(unittest.TestCase):
    def run_main(self, outputs, extra=()):
        clock = FakeClock()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = kp.main(["user/kernel", "--interval", "10",
                            "--max-wait", "30", *extra],
                           runner=scripted(outputs),
                           sleep=clock.sleep, clock=clock)
        return code, out.getvalue()

    def test_complete_exit_0_one_line(self):
        code, out = self.run_main(["RUNNING", "COMPLETE"])
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIn("user/kernel COMPLETE polls=2", out)

    def test_non_complete_exit_1_one_line(self):
        for outputs in (["ERROR"], ["CANCEL_ACKNOWLEDGED"],
                        ["RUNNING"], ["WAT"], [(1, "", "boom")]):
            code, out = self.run_main(outputs)
            self.assertEqual(code, 1, outputs)
            self.assertEqual(len(out.strip().splitlines()), 1, outputs)


if __name__ == "__main__":
    unittest.main()
