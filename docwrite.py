"""Step 15 · Writing documents: create Word, Excel, PDF and PowerPoint files.

The inverse of documents.py. A .docx and .xlsx are ZIP+XML, and a basic text PDF
is a handful of objects, so the standard library builds all three — no dependency.
A valid .pptx has many interlinked parts, so that one uses the python-pptx library
(optional, like pypdf for reading PDFs); without it we say so clearly.

The model reaches this through the write_document tool. Content conventions:
  .docx / .pdf  — plain text, one paragraph/line per newline
  .xlsx         — CSV rows (commas; quote fields that contain commas)
  .pptx         — slides separated by a blank line; first line of each is the title

Part of pk-agent · by Pranav Kulkarni.
"""

import csv
import io
import os
import textwrap
import zipfile
from xml.sax.saxutils import escape

import config
import tools

P = "http://schemas.openxmlformats.org/package/2006/relationships"
O = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _write_zip(full, members):
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    with zipfile.ZipFile(full, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)


def _rel(workdir_path):
    return os.path.relpath(workdir_path, config.WORKDIR)


# ---------- Word ----------
def _docx(full, content):
    paragraphs = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>'
        for line in content.split("\n"))
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f'<w:body>{paragraphs}<w:sectPr/></w:body></w:document>')
    _write_zip(full, {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Types xmlns="{P.replace("/relationships", "/content-types")}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels":
            f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{O}/officeDocument" '
            'Target="word/document.xml"/></Relationships>',
        "word/document.xml": document,
    })
    return f"wrote {content.count(chr(10)) + 1} paragraphs to {_rel(full)}"


# ---------- Excel ----------
def _col(index):
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _is_number(value):
    try:
        float(value)
        return value.strip() != ""
    except ValueError:
        return False


def _xlsx(full, content):
    rows = list(csv.reader(io.StringIO(content)))
    xml_rows = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            ref = f"{_col(c)}{r}"
            if _is_number(value):
                cells.append(f'<c r="{ref}"><v>{escape(value)}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is>'
                             f'<t xml:space="preserve">{escape(value)}</t></is></c>')
        xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(xml_rows)}</sheetData></worksheet>')
    _write_zip(full, {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Types xmlns="{P.replace("/relationships", "/content-types")}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels":
            f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{O}/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml":
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'xmlns:r="{O}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels":
            f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{O}/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": sheet,
    })
    return f"wrote {len(rows)} rows to {_rel(full)}"


# ---------- PDF ----------
def _pdf(full, content):
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = []
    for line in content.split("\n"):
        lines.extend(textwrap.wrap(line, 95) or [""])
    pages = [lines[i:i + 50] for i in range(0, len(lines), 50)] or [[""]]

    objs = [b"<</Type/Catalog/Pages 2 0 R>>", None,
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    page_ids = []
    for page in pages:
        drawn = b"".join(b"(" + esc(ln).encode("latin-1", "replace") + b") Tj T*\n" for ln in page)
        stream = b"BT /F1 11 Tf 54 740 Td 14 TL\n" + drawn + b"ET"
        objs.append(b"<</Length %d>>\nstream\n%s\nendstream" % (len(stream), stream))
        content_id = len(objs)
        objs.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents %d 0 R"
                    b"/Resources<</Font<</F1 3 0 R>>>>>>" % content_id)
        page_ids.append(len(objs))
    kids = b"[" + b" ".join(b"%d 0 R" % pid for pid in page_ids) + b"]"
    objs[1] = b"<</Type/Pages/Kids %s/Count %d>>" % (kids, len(page_ids))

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
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    with open(full, "wb") as f:
        f.write(pdf)
    return f"wrote {len(pages)} page(s) to {_rel(full)}"


# ---------- PowerPoint ----------
def _pptx(full, content):
    try:
        from pptx import Presentation
    except ImportError:
        return "ERROR: creating .pptx needs python-pptx — install with `pip install python-pptx`."
    prs = Presentation()
    blocks = [b for b in content.split("\n\n") if b.strip()] or [""]
    for block in blocks:
        lines = block.strip().splitlines()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = lines[0] if lines else ""
        if len(lines) > 1:
            slide.placeholders[1].text = "\n".join(lines[1:])
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    prs.save(full)
    return f"wrote {len(blocks)} slide(s) to {_rel(full)}"


def create(path, content):
    """Create a .docx, .xlsx, .pdf or .pptx file from text content."""
    full = tools.inside_sandbox(path)  # same path jail as every file tool
    ext = os.path.splitext(full)[1].lower()
    writers = {".docx": _docx, ".xlsx": _xlsx, ".pdf": _pdf, ".pptx": _pptx}
    if ext not in writers:
        return (f"ERROR: can't create {ext or 'that'}; supported: .docx .xlsx .pptx .pdf "
                "(use write_file for plain text).")
    try:
        return writers[ext](full, content or "")
    except Exception as error:
        return f"ERROR: couldn't create the {ext} file: {error}"
