"""Tools: the sandbox jail, the file tools, and running commands."""

import os
import shutil
import tempfile
import unittest

import config
import tools


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        self.saved_sandbox = config.SANDBOX
        config.WORKDIR = os.path.realpath(self.tmp)
        config.SANDBOX = "local"  # keep command tests off Docker and deterministic
        tools.APPROVED.clear()

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        config.SANDBOX = self.saved_sandbox
        tools.APPROVED.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- the sandbox jail (the security-critical part) ---
    def test_write_then_read_roundtrip(self):
        tools.write_file("a.txt", "hello")
        self.assertEqual(tools.read_file("a.txt"), "hello")

    def test_parent_path_is_blocked(self):
        with self.assertRaises(PermissionError):
            tools.inside_sandbox("../escape.txt")

    def test_is_allowed_inside_but_not_outside(self):
        self.assertTrue(tools.is_allowed("sub/file.txt"))
        outside = os.path.join(os.path.dirname(config.WORKDIR), "outside.txt")
        self.assertFalse(tools.is_allowed(outside))

    def test_approved_path_becomes_allowed(self):
        outside = os.path.join(os.path.dirname(config.WORKDIR), "outside.txt")
        self.assertFalse(tools.is_allowed(outside))
        tools.APPROVED.add(tools.resolve(outside))
        self.assertTrue(tools.is_allowed(outside))

    # --- file tools ---
    def test_edit_requires_exactly_one_match(self):
        tools.write_file("f.txt", "foo bar foo")
        self.assertIn("appears 2 times", tools.edit_file("f.txt", "foo", "X"))
        tools.write_file("g.txt", "foo bar")
        tools.edit_file("g.txt", "foo", "X")
        self.assertEqual(tools.read_file("g.txt"), "X bar")

    def test_find_files_by_glob(self):
        tools.write_file("a.py", "")
        tools.write_file("b.txt", "")
        out = tools.find_files("*.py", ".")
        self.assertIn("a.py", out)
        self.assertNotIn("b.txt", out)

    def test_search_text_matches_and_skips_binary(self):
        tools.write_file("note.txt", "hello world\nsecond line")
        with open(tools.inside_sandbox("bin.dat"), "wb") as f:
            f.write(b"\x00\x01hello\x00")  # binary: contains 'hello' but should be skipped
        out = tools.search_text("hello", ".")
        self.assertIn("note.txt:1", out)
        self.assertNotIn("bin.dat", out)

    # --- commands ---
    def test_run_command_reports_exit_and_output(self):
        out = tools.run_command("echo hi")
        self.assertIn("exit code 0", out)
        self.assertIn("hi", out)

    def test_environment_hides_secrets(self):
        os.environ["PKTEST_API_KEY"] = "sekret"
        try:
            env = tools.environment_without_secrets()
            self.assertNotIn("PKTEST_API_KEY", env)
        finally:
            del os.environ["PKTEST_API_KEY"]

    def test_sandbox_docker_dispatches_to_container(self):
        saved = config.SANDBOX
        saved_fn = tools.run_in_docker
        seen = {}
        config.SANDBOX = "docker"
        tools.run_in_docker = lambda cmd: seen.setdefault("cmd", cmd) or "exit code 0\nok"
        try:
            tools.run_command("echo hi")
            self.assertEqual(seen["cmd"], "echo hi")
        finally:
            config.SANDBOX = saved
            tools.run_in_docker = saved_fn

    def test_sandbox_auto_uses_docker_when_available(self):
        saved_avail, saved_docker = tools.docker_available, tools.run_in_docker
        seen = {}
        config.SANDBOX = "auto"
        tools.docker_available = lambda: True
        tools.run_in_docker = lambda cmd: seen.setdefault("cmd", cmd) or "exit code 0\nok"
        try:
            tools.run_command("echo hi")
            self.assertEqual(seen["cmd"], "echo hi")
        finally:
            tools.docker_available, tools.run_in_docker = saved_avail, saved_docker

    def test_sandbox_auto_falls_back_to_local(self):
        saved_avail = tools.docker_available
        config.SANDBOX = "auto"
        tools.docker_available = lambda: False
        try:
            out = tools.run_command("echo hi")
            self.assertIn("exit code 0", out)  # ran locally
            self.assertIn("hi", out)
        finally:
            tools.docker_available = saved_avail

    def test_run_in_docker_reports_missing_docker(self):
        saved_run = tools.subprocess.run
        tools.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())
        try:
            message = tools.run_in_docker("echo hi")
            self.assertIn("docker", message.lower())
        finally:
            tools.subprocess.run = saved_run

    def test_schemas_cover_every_tool(self):
        names = {t["function"]["name"] for t in tools.schemas()}
        for expected in ("read_file", "write_file", "edit_file", "list_files",
                         "find_files", "search_text", "run_command"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
