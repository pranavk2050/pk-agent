"""Sessions: saving, loading, and listing conversations."""

import os
import shutil
import tempfile
import unittest

import session


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_dir = session.SESSIONS_DIR
        session.SESSIONS_DIR = self.tmp

    def tearDown(self):
        session.SESSIONS_DIR = self.saved_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_save_load_roundtrip(self):
        messages = [{"role": "system", "content": "s"},
                    {"role": "user", "content": "hi"},
                    {"role": "assistant", "content": "yo"}]
        session.save("sid1", messages)
        self.assertEqual(session.load("sid1"), messages)

    def test_system_only_session_is_not_saved(self):
        session.save("empty", [{"role": "system", "content": "s"}])
        self.assertIsNone(session.load("empty"))

    def test_latest_id_and_summary(self):
        session.save("aaa", [{"role": "system", "content": "s"},
                             {"role": "user", "content": "1"}])
        self.assertEqual(session.latest_id(), "aaa")
        self.assertIn("aaa", session.summary())

    def test_load_missing_returns_none(self):
        self.assertIsNone(session.load("does-not-exist"))


if __name__ == "__main__":
    unittest.main()
