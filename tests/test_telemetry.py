"""Telemetry: structured logging of model and tool calls."""

import json
import os
import shutil
import tempfile
import unittest

import telemetry


class TelemetryTest(unittest.TestCase):
    def setUp(self):
        self.saved_log = telemetry.LOG
        self.tmp = tempfile.mkdtemp()
        telemetry.LOG = os.path.join(self.tmp, "telemetry.jsonl")

    def tearDown(self):
        telemetry.LOG = self.saved_log
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_timer_returns_elapsed_ms(self):
        elapsed = telemetry.timer()
        self.assertIsInstance(elapsed(), int)
        self.assertGreaterEqual(elapsed(), 0)

    def test_log_writes_json_lines(self):
        telemetry.log("model", model="x", ms=12)
        telemetry.log("tool", name="read_file", ms=1)
        with open(telemetry.LOG, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        self.assertEqual([r["event"] for r in records], ["model", "tool"])
        self.assertEqual(records[0]["model"], "x")
        self.assertEqual(records[1]["name"], "read_file")

    def test_summary_counts_models_tools_and_blocked(self):
        telemetry.log("model", model="x", ms=10)
        telemetry.log("tool", name="run_command", ms=5)
        telemetry.log("tool", name="run_command", blocked=True, reason="nope")
        report = telemetry.summary()
        self.assertIn("1 model calls", report)
        self.assertIn("2 tool calls", report)
        self.assertIn("1 blocked", report)

    def test_summary_without_log(self):
        self.assertIn("no telemetry", telemetry.summary())


if __name__ == "__main__":
    unittest.main()
