"""Guardrails: the deny-list, permission modes, and allow/deny rules.

These are the checks that decide whether a tool call runs, so they're worth
testing hard. Every case here returns a decision without hitting the interactive
prompt (that path calls input()).
"""

import json
import os
import shutil
import tempfile
import unittest

import config
import guardrails
import tools


class GuardrailsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        self.saved_mode = config.MODE
        self.saved_rules = guardrails.RULES
        self.saved_rules_file = guardrails.RULES_FILE
        config.WORKDIR = os.path.realpath(self.tmp)
        config.MODE = "ask"
        guardrails.RULES = {"allow": [], "deny": []}
        guardrails.RULES_FILE = os.path.join(self.tmp, "settings.json")
        tools.APPROVED.clear()

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        config.MODE = self.saved_mode
        guardrails.RULES = self.saved_rules
        guardrails.RULES_FILE = self.saved_rules_file
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_denylist_blocks_dangerous_commands(self):
        for command in ("rm -rf /", "sudo reboot", "mkfs.ext4 /dev/sda"):
            self.assertIsNotNone(guardrails.check("run_command", {"command": command}),
                                 f"{command!r} should be blocked")

    def test_safe_tool_runs_without_asking(self):
        self.assertIsNone(guardrails.check("read_file", {"path": "x.txt"}))

    def test_read_only_mode_blocks_writes_allows_reads(self):
        config.MODE = "read-only"
        self.assertIsNotNone(guardrails.check("write_file", {"path": "x.txt", "content": "y"}))
        self.assertIsNone(guardrails.check("read_file", {"path": "x.txt"}))

    def test_auto_mode_allows(self):
        config.MODE = "auto"
        self.assertIsNone(guardrails.check("run_command", {"command": "echo hi"}))

    def test_allow_rule_bypasses_prompt(self):
        guardrails.RULES["allow"].append("run_command:npm *")
        self.assertIsNone(guardrails.check("run_command", {"command": "npm test"}))

    def test_deny_rule_blocks(self):
        guardrails.RULES["deny"].append("write_file:*.env")
        self.assertIsNotNone(guardrails.check("write_file", {"path": ".env", "content": "x"}))

    def test_rule_matches_globbing(self):
        self.assertTrue(guardrails.rule_matches(
            "run_command:git push *", "run_command", {"command": "git push origin"}))
        self.assertFalse(guardrails.rule_matches(
            "run_command:git push *", "run_command", {"command": "git status"}))

    def test_add_rule_persists_to_file(self):
        guardrails.add_rule("allow", "run_command:ls")
        with open(guardrails.RULES_FILE) as f:
            self.assertIn("run_command:ls", json.load(f)["permissions"]["allow"])

    def test_subject_is_command_or_path(self):
        self.assertEqual(guardrails.subject("run_command", {"command": "ls"}), "ls")
        self.assertEqual(guardrails.subject("write_file", {"path": "a.txt"}), "a.txt")


if __name__ == "__main__":
    unittest.main()
