"""The Claude-Code-style UX features: background commands, rewind, todos,
and custom slash commands."""

import os
import shutil
import sys
import tempfile
import time
import unittest

import agent
import background
import commands
import config
import todos


class BackgroundTest(unittest.TestCase):
    def setUp(self):
        self.saved_workdir = config.WORKDIR
        config.WORKDIR = tempfile.mkdtemp()

    def tearDown(self):
        background.shutdown()
        shutil.rmtree(config.WORKDIR, ignore_errors=True)
        config.WORKDIR = self.saved_workdir

    def test_start_runs_and_output_is_captured(self):
        started = background.start(f'{sys.executable} -c "print(1234)"')
        job_id = started.split()[1].rstrip(":")
        for _ in range(50):
            if "exited" in background.check(job_id):
                break
            time.sleep(0.1)
        self.assertIn("1234", background.check(job_id))

    def test_check_unknown_job(self):
        self.assertIn("ERROR", background.check("bg999"))

    def test_stop(self):
        started = background.start(f'{sys.executable} -c "import time; time.sleep(30)"')
        job_id = started.split()[1].rstrip(":")
        self.assertIn("stopped", background.stop(job_id))


class RewindTest(unittest.TestCase):
    def tearDown(self):
        agent.CHECKPOINTS.clear()

    def test_checkpoint_then_rewind_restores(self):
        agent.CHECKPOINTS.clear()
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "one"}]
        agent.checkpoint(messages)
        messages.append({"role": "user", "content": "two"})
        self.assertTrue(agent.rewind(messages))
        self.assertEqual([m["content"] for m in messages], ["s", "one"])

    def test_rewind_with_nothing_returns_false(self):
        agent.CHECKPOINTS.clear()
        self.assertFalse(agent.rewind([{"role": "system", "content": "s"}]))


class TodosTest(unittest.TestCase):
    def setUp(self):
        todos.clear()

    def tearDown(self):
        todos.clear()

    def test_add_complete_show(self):
        todos.add("write tests")
        todos.add("ship it")
        self.assertIn("write tests", todos.show())
        todos.complete("write")
        self.assertIn("[x] write tests", todos.show())
        self.assertIn("[ ] ship it", todos.show())

    def test_complete_unknown(self):
        self.assertIn("no open todo", todos.complete("nonexistent"))


class CommandsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved = commands.COMMANDS_DIR
        commands.COMMANDS_DIR = self.tmp
        with open(os.path.join(self.tmp, "explain.md"), "w", encoding="utf-8") as f:
            f.write("Explain this:\n\n$ARGUMENTS")
        with open(os.path.join(self.tmp, "standup.md"), "w", encoding="utf-8") as f:
            f.write("Give me a standup update.")

    def tearDown(self):
        commands.COMMANDS_DIR = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_find_lists_commands(self):
        self.assertEqual(set(commands.find()), {"explain", "standup"})

    def test_run_substitutes_arguments(self):
        self.assertEqual(commands.run("explain", "recursion"), "Explain this:\n\nrecursion")

    def test_run_appends_when_no_placeholder(self):
        self.assertEqual(commands.run("standup", "today"),
                         "Give me a standup update.\n\ntoday")


class InterruptTest(unittest.TestCase):
    def tearDown(self):
        agent.INTERRUPT.clear()

    def test_agent_loop_stops_when_interrupted(self):
        import gateway
        saved = gateway.chat
        called = {"n": 0}

        def fake(*a, **k):
            called["n"] += 1
            return {"role": "assistant", "content": "should not be reached"}

        gateway.chat = fake
        agent.INTERRUPT.set()
        try:
            result = agent.agent_loop([{"role": "system", "content": "s"},
                                       {"role": "user", "content": "hi"}])
            self.assertEqual(result, "")
            self.assertEqual(called["n"], 0)  # the model was never called
        finally:
            gateway.chat = saved


class SlashNamesTest(unittest.TestCase):
    def test_includes_builtin_commands(self):
        names = agent.slash_names()
        for expected in ("/help", "/model", "/mode", "/mcp", "/image", "/todos", "/rewind"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
