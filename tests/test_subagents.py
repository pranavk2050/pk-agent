"""Sub-agents: delegate runs a focused task in its own context, and
delegate_parallel runs several at once. The model is stubbed so these are
deterministic and need no network."""

import threading
import unittest

import agent
import gateway
import tools


class SubagentTest(unittest.TestCase):
    def setUp(self):
        self.saved_chat = gateway.chat
        agent._SUBAGENT.depth = 0

    def tearDown(self):
        gateway.chat = self.saved_chat
        agent._SUBAGENT.depth = 0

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
        agent._SUBAGENT.depth = agent.MAX_SUBAGENT_DEPTH
        self.assertIn("deep", agent.run_subagent("x").lower())

    def test_tools_are_registered(self):
        names = {t["function"]["name"] for t in tools.schemas()}
        self.assertIn("delegate", names)
        self.assertIn("delegate_parallel", names)
        # the array schema is carried through, not flattened to a string
        self.assertEqual(tools.RAW_SCHEMAS["delegate_parallel"]["properties"]["tasks"]["type"], "array")

    def test_parallel_returns_every_result_labelled(self):
        gateway.chat = lambda messages, schemas, on_token=None: {
            "role": "assistant", "content": "ok"}
        out = agent.delegate_parallel(["a", "b", "c"])
        self.assertEqual(out.count("ok"), 3)
        self.assertIn("[task 1]", out)
        self.assertIn("[task 3]", out)

    def test_parallel_actually_runs_concurrently(self):
        # A barrier that only releases once all three sub-agents have reached the
        # model call at the same time. If they ran one after another it would time
        # out and the results wouldn't all be "ok".
        barrier = threading.Barrier(3, timeout=5)

        def fake(messages, schemas, on_token=None):
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                return {"role": "assistant", "content": "NOT-CONCURRENT"}
            return {"role": "assistant", "content": "ok"}

        gateway.chat = fake
        out = agent.delegate_parallel(["a", "b", "c"])
        self.assertEqual(out.count("ok"), 3)

    def test_parallel_rejects_non_list(self):
        self.assertIn("ERROR", agent.delegate_parallel("not a list"))

    def test_parallel_respects_concurrency_cap(self):
        # Cap at 2; a barrier of 2 lets exactly the capped number run together, so
        # the observed peak proves the semaphore holds (it would be 4 without it).
        saved_cap = agent._CONCURRENCY
        agent._CONCURRENCY = threading.Semaphore(2)
        peak = {"now": 0, "max": 0}
        lock = threading.Lock()
        gate = threading.Barrier(2, timeout=5)

        def fake(messages, schemas, on_token=None):
            with lock:
                peak["now"] += 1
                peak["max"] = max(peak["max"], peak["now"])
            try:
                gate.wait()
            except threading.BrokenBarrierError:
                pass
            with lock:
                peak["now"] -= 1
            return {"role": "assistant", "content": "ok"}

        gateway.chat = fake
        try:
            agent.delegate_parallel(["a", "b", "c", "d"])
            self.assertEqual(peak["max"], 2)  # capped at 2, never all 4 at once
        finally:
            agent._CONCURRENCY = saved_cap


if __name__ == "__main__":
    unittest.main()
