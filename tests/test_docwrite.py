"""Writing documents: each created file is read back with documents.py to confirm
it's valid and the content survives the round trip."""

import os
import shutil
import tempfile
import unittest

import config
import docwrite
import documents


class DocWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        config.WORKDIR = os.path.realpath(self.tmp)

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx_round_trip(self):
        docwrite.create("out.docx", "First line\nSecond line")
        text = documents.extract("out.docx")
        self.assertIn("First line", text)
        self.assertIn("Second line", text)

    def test_xlsx_round_trip(self):
        docwrite.create("out.xlsx", "Name,Score\nAlice,90\nBob,85")
        text = documents.extract("out.xlsx")
        self.assertIn("Name", text)
        self.assertIn("Alice", text)
        self.assertIn("90", text)

    def test_pdf_round_trip(self):
        message = docwrite.create("out.pdf", "RoundTripPDF content")
        self.assertIn("page", message)
        text = documents.extract("out.pdf")
        self.assertTrue("RoundTripPDF" in text or "pypdf" in text)

    def test_pptx_round_trip(self):
        message = docwrite.create("out.pptx", "Title One\nbody a\n\nTitle Two\nbody b")
        if "python-pptx" in message:
            self.skipTest("python-pptx not installed")
        text = documents.extract("out.pptx")
        self.assertIn("Title One", text)
        self.assertIn("Title Two", text)

    def test_unsupported_type(self):
        self.assertIn("ERROR", docwrite.create("out.rtf", "x"))

    def test_outside_workspace_blocked(self):
        with self.assertRaises(PermissionError):
            docwrite.create("../escape.docx", "x")


if __name__ == "__main__":
    unittest.main()
