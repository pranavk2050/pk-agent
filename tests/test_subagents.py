"""Sub-agents: delegate runs a focused task in its own context. The model is
stubbed so these are deterministic and need no network."""

import unittest

import agent
import gateway
import tools


class SubagentTest(unittest.TestCase):
    def setUp(self):
        self.saved_chat = gateway.chat
        agent.SUBAGENT_DEPTH = 0

    def tearDown(self):
        gateway.chat = self.saved_chat
        agent.SUBAGENT_DEPTH = 0

    def test_returns_final_text(self):
        gateway.chat = lambda messages, schemas, on_token=None: {
            "role": "assistant", "content": "result: 42"}
        self.assertEqual(agent.run_subagent("do a thing"), "result: 42")

    def test_runs_a_tool_then_answers(self):
        calls = {"n": 0}

        def fake(messages, schemas, on_token=None):
            calls["n"] += 1
            if calls["n"] == 1:
                return {"role": "assistant", "content": "",
                        "tool_calls": [{"id": "1", "type": "function",
                                        "function": {"name": "list_files",
                                                     "arguments": '{"path": "."}'}}]}
            return {"role": "assistant", "content": "done"}

        gateway.chat = fake
        self.assertEqual(agent.run_subagent("look around"), "done")
        self.assertEqual(calls["n"], 2)  # one tool turn, then the answer

    def test_depth_limit_is_enforced(self):
        agent.SUBAGENT_DEPTH = agent.MAX_SUBAGENT_DEPTH
        self.assertIn("deep", agent.run_subagent("x").lower())

    def test_delegate_is_registered_as_a_tool(self):
        self.assertIn("delegate", tools.TOOLS)
        self.assertIn("delegate", {t["function"]["name"] for t in tools.schemas()})


if __name__ == "__main__":
    unittest.main()
