"""Step 14 · Documents: pull text out of Office files and PDFs.

A .docx, .xlsx or .pptx is really a ZIP of XML, so the standard library (zipfile +
ElementTree) is enough to read them — no dependency. PDF is its own format and
needs the small `pypdf` package; if it isn't installed we say so clearly instead
of returning garbage. Legacy binary .doc/.xls/.ppt aren't supported.

The model reaches this through the read_document tool.

Part of pk-agent · by Pranav Kulkarni.
"""

import os
import xml.etree.ElementTree as ET
import zipfile

import tools

MAX_CHARS = 20_000  # a document can be huge; don't flood the model's context

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"       # Word
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"          # Excel
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"              # PowerPoint text


def _docx_text(full):
    with zipfile.ZipFile(full) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    paragraphs = []
    for p in root.iter(W + "p"):  # recursive: also catches text inside tables
        paragraphs.append("".join(t.text or "" for t in p.iter(W + "t")))
    return "\n".join(line for line in paragraphs if line.strip())


def _xlsx_text(full):
    with zipfile.ZipFile(full) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(S + "si"):
                shared.append("".join(t.text or "" for t in si.iter(S + "t")))
        sheets = sorted(n for n in names
                        if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        blocks = []
        for sheet in sheets:
            rows = []
            for row in ET.fromstring(z.read(sheet)).iter(S + "row"):
                cells = []
                for c in row.iter(S + "c"):
                    v = c.find(S + "v")
                    if c.get("t") == "s" and v is not None:
                        cells.append(shared[int(v.text)])
                    elif c.get("t") == "inlineStr":
                        inline = c.find(S + "is")
                        cells.append("".join(t.text or "" for t in inline.iter(S + "t"))
                                     if inline is not None else "")
                    else:
                        cells.append(v.text if v is not None and v.text else "")
                rows.append("\t".join(cells))
            blocks.append("\n".join(rows))
        return "\n\n".join(blocks)


def _pptx_text(full):
    with zipfile.ZipFile(full) as z:
        slides = sorted((n for n in z.namelist()
                         if n.startswith("ppt/slides/slide") and n.endswith(".xml")),
                        key=lambda n: int("".join(filter(str.isdigit, os.path.basename(n))) or 0))
        out = []
        for i, slide in enumerate(slides, 1):
            texts = [t.text for t in ET.fromstring(z.read(slide)).iter(A + "t") if t.text]
            out.append(f"[slide {i}]\n" + "\n".join(texts))
        return "\n\n".join(out)


def _pdf_text(full):
    try:
        import pypdf
    except ImportError:
        return ("ERROR: reading PDF needs the pypdf package — install it with "
                "`pip install pypdf`. (.docx/.xlsx/.pptx work without it.)")
    try:
        pages = pypdf.PdfReader(full).pages
        return "\n\n".join(page.extract_text() or "" for page in pages).strip() or "(no extractable text)"
    except Exception as error:
        return f"ERROR: couldn't read the PDF: {error}"


def extract(path):
    """Read text from a PDF, Word, Excel or PowerPoint file in the workspace."""
    full = tools.inside_sandbox(path)  # same path jail as every file tool
    ext = os.path.splitext(full)[1].lower()
    readers = {".docx": _docx_text, ".xlsx": _xlsx_text, ".pptx": _pptx_text, ".pdf": _pdf_text}
    if ext in readers:
        try:
            result = readers[ext](full)
        except (zipfile.BadZipFile, ET.ParseError, KeyError) as error:
            return f"ERROR: that doesn't look like a valid {ext} file: {error}"
    elif ext in (".doc", ".xls", ".ppt"):
        return (f"ERROR: {ext} is a legacy binary format pk-agent can't read. "
                f"Open it and save as {ext}x (e.g. .docx), then try again.")
    else:
        return f"ERROR: not a document type I can read ({ext or 'no extension'}); use read_file for plain text."
    return result[:MAX_CHARS] + "\n...(truncated)" if len(result) > MAX_CHARS else result
