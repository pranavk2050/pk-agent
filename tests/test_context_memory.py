"""Context budgeting (no model call) and long-term memory."""

import os
import shutil
import tempfile
import unittest

import config
import context
import memory


class ContextTest(unittest.TestCase):
    def test_split_turns_groups_by_user_message(self):
        messages = [{"role": "system", "content": "s"},
                    {"role": "user", "content": "a"},
                    {"role": "assistant", "content": "b"},
                    {"role": "user", "content": "c"}]
        self.assertEqual(len(context.split_turns(messages)), 2)

    def test_estimate_tokens_scales_with_size(self):
        self.assertGreater(context.estimate_tokens([{"role": "user", "content": "x" * 400}]), 50)

    def test_trim_results_shortens_old_tool_output(self):
        saved = config.CONTEXT_TOKENS
        config.CONTEXT_TOKENS = 1  # force "over budget"
        try:
            messages = [{"role": "system", "content": "s"}] + [
                {"role": "tool", "tool_call_id": "1", "content": "y" * 5000} for _ in range(6)]
            context.trim_results(messages, keep_last=1, limit=100)
            self.assertTrue(any("trimmed" in m["content"] for m in messages[:-1]))
        finally:
            config.CONTEXT_TOKENS = saved


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        config.WORKDIR = self.tmp

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_remember_then_load(self):
        self.assertIn("nothing yet", memory.load())
        memory.remember("the sky is blue")
        self.assertIn("the sky is blue", memory.load())


if __name__ == "__main__":
    unittest.main()
