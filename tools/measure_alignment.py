"""Measures the aligner against the truth: Word's own answer for the page of every paragraph.

    python tools/measure_alignment.py report.docx [...]        (Windows with Microsoft Word)

For each report: a temporary copy gets one hidden bookmark per paragraph, Word is asked which page
each bookmark is on, Word exports that same copy to PDF, and the aligner's answers are compared.
"""
from __future__ import annotations

import gc
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

from reportcheck.reader import read_report
from reportcheck.reader.docx_parser import DocxParser
from reportcheck.reader.style_resolver import w


class Marker(DocxParser):
    """The normal parser, also remembering which XML element each paragraph index came from."""

    def _paragraph(self, el, **kw):
        p = super()._paragraph(el, **kw)
        self.__dict__.setdefault("elements", {})[p.index] = el
        return p


def add_bookmarks(src: Path, dst: Path):
    parser = Marker(src)
    parser.parse()
    for i, el in parser.elements.items():
        start, end = etree.Element(w("bookmarkStart")), etree.Element(w("bookmarkEnd"))
        start.set(w("id"), str(900000 + i))
        start.set(w("name"), f"rgp{i}")
        end.set(w("id"), str(900000 + i))
        at = 1 if el.find(w("pPr")) is not None else 0
        el.insert(at, start)
        el.insert(at + 1, end)
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                data = etree.tostring(parser.root, xml_declaration=True, encoding="UTF-8", standalone=True)
            zout.writestr(item, data)


def truth_from_word(docx: Path, pdf: Path) -> dict[int, int]:
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible, word.DisplayAlerts = False, 0
    try:
        d = word.Documents.Open(str(docx), AddToRecentFiles=False)
        d.Repaginate()
        d.ExportAsFixedFormat(str(pdf), 17)
        d.Bookmarks.ShowHidden = True
        pages = {int(b.Name[3:]): b.Range.Information(3) for b in d.Bookmarks if b.Name.startswith("rgp")}
        d.Close(False)
        return pages
    finally:
        d = None  # let go of Word's objects before Word itself goes away
        gc.collect()
        word.Quit(0)


def measure(docx: Path) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="align-"))
    try:
        marked, pdf = tmp / "marked.docx", tmp / "marked.pdf"
        add_bookmarks(docx, marked)
        truth = truth_from_word(marked, pdf)
        doc = read_report(marked, pdf)
        rows = [p for p in doc.paragraphs if p.text.strip() and not p.in_textbox and p.index in truth]
        exact = [p for p in rows if p.page_exact]
        heads = [h.paragraph for h in doc.headings if h.paragraph.index in truth]
        return dict(name=docx.stem, pages=len(doc.pages), verdict=doc.alignment.verdict,
                    words_matched=doc.alignment.matched_share, pdf_words_matched=doc.alignment.pdf_share,
                    paragraphs=len(rows), located=len(exact), right_page=sum(p.page == truth[p.index] for p in exact),
                    headings=len(heads), headings_right=sum(p.page == truth[p.index] for p in heads),
                    wrong=[(p.index, p.page, truth[p.index]) for p in exact if p.page != truth[p.index]])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        m = measure(Path(arg).resolve())
        print(f"{m['name']}: {m['pages']} pages, {m['verdict']}, words matched {m['words_matched']:.1%} / {m['pdf_words_matched']:.1%}, "
              f"paragraphs located {m['located']}/{m['paragraphs']}, on the right page {m['right_page']}/{m['located']}, "
              f"headings right {m['headings_right']}/{m['headings']}")
        if m["wrong"]:
            print("   wrong (paragraph, ours, Word):", m["wrong"][:10])
