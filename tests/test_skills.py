"""Skills: reading a SKILL.md header and loading instructions."""

import os
import shutil
import tempfile
import unittest

import skills


class SkillsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_dir = skills.SKILLS_DIR
        skills.SKILLS_DIR = self.tmp
        folder = os.path.join(self.tmp, "demo")
        os.makedirs(folder)
        with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: demo\ndescription: A demo skill.\n---\nDo the thing.")

    def tearDown(self):
        skills.SKILLS_DIR = self.saved_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_find_and_summary(self):
        self.assertIn("demo", skills.find())
        self.assertIn("A demo skill", skills.summary())

    def test_use_skill_returns_body_or_error(self):
        self.assertIn("Do the thing", skills.use_skill("demo"))
        self.assertIn("no skill", skills.use_skill("ghost").lower())

    def test_read_splits_header_and_body(self):
        header, body = skills.read(os.path.join(self.tmp, "demo", "SKILL.md"))
        self.assertEqual(header["name"], "demo")
        self.assertEqual(body, "Do the thing.")


if __name__ == "__main__":
    unittest.main()
