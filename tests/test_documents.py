"""Documents: extracting text from .docx/.xlsx/.pptx (stdlib) and .pdf (pypdf).
Minimal valid files are built inline so the tests need no fixtures."""

import os
import shutil
import tempfile
import unittest
import zipfile

import config
import documents
import tools


def _zip(path, members):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)


def make_docx(path, text):
    _zip(path, {"word/document.xml":
                '<?xml version="1.0"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>'})


def make_xlsx(path):
    _zip(path, {
        "xl/sharedStrings.xml":
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<si><t>Widget</t></si></sst>',
        "xl/worksheets/sheet1.xml":
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row><c t="s"><v>0</v></c><c><v>42</v></c></row></sheetData></worksheet>'})


def make_pptx(path, text):
    _zip(path, {"ppt/slides/slide1.xml":
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                f'<a:t>{text}</a:t></p:sld>'})


def make_pdf(path, text):
    objs = [b"<</Type/Catalog/Pages 2 0 R>>",
            b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>",
            None,
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    stream = b"BT /F1 24 Tf 72 700 Td (" + text.encode() + b") Tj ET"
    objs[3] = b"<</Length %d>>\nstream\n%s\nendstream" % (len(stream), stream)
    pdf = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        pdf += b"%010d 00000 n \n" % off
    pdf += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    with open(path, "wb") as f:
        f.write(pdf)


class DocumentsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        config.WORKDIR = os.path.realpath(self.tmp)

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx(self):
        make_docx(os.path.join(self.tmp, "a.docx"), "Hello from Word")
        self.assertIn("Hello from Word", documents.extract("a.docx"))

    def test_xlsx(self):
        make_xlsx(os.path.join(self.tmp, "b.xlsx"))
        result = documents.extract("b.xlsx")
        self.assertIn("Widget", result)
        self.assertIn("42", result)

    def test_pptx(self):
        make_pptx(os.path.join(self.tmp, "c.pptx"), "Slide heading")
        result = documents.extract("c.pptx")
        self.assertIn("Slide heading", result)
        self.assertIn("[slide 1]", result)

    def test_pdf(self):
        make_pdf(os.path.join(self.tmp, "d.pdf"), "ZEBRApdf")
        result = documents.extract("d.pdf")
        # with pypdf installed we get the text; without it, a clear install message
        self.assertTrue("ZEBRApdf" in result or "pypdf" in result)

    def test_legacy_binary_is_rejected_clearly(self):
        self.assertIn("legacy", documents.extract("old.doc"))

    def test_unknown_type(self):
        self.assertIn("not a document", documents.extract("archive.zip"))

    def test_outside_workspace_blocked(self):
        with self.assertRaises(PermissionError):
            documents.extract("../escape.docx")

    def test_read_file_redirects_documents(self):
        self.assertIn("read_document", tools.read_file("report.pdf"))


if __name__ == "__main__":
    unittest.main()
