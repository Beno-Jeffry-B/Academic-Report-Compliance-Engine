"""Reports made and exported by Microsoft Word itself."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path


@contextmanager
def word():
    import win32com.client

    app = win32com.client.DispatchEx("Word.Application")
    app.Visible, app.DisplayAlerts = False, 0
    try:
        yield app
    finally:
        app.Quit(0)  # 0 = never ask to save, or a hidden Word would hang around


def finish(app, src: Path, dst: Path, harder=False):
    """Word fills in the contents, saves its own .docx, and exports the PDF."""
    d = app.Documents.Open(str(src), AddToRecentFiles=False)
    if harder:
        make_harder(d)
    for toc in d.TablesOfContents:
        toc.Update()
    d.SaveAs2(str(dst), 16)
    d.ExportAsFixedFormat(str(dst.with_suffix(".pdf")), 17)
    d.Close(False)


def make_harder(d):
    """Layout that disturbs the order or spelling of the PDF text."""
    d.AutoHyphenation = True
    body = [p for p in d.Paragraphs if len(p.Range.Text) > 300]
    for n, p in enumerate(body[10:60:7]):
        note = d.Footnotes.Add(p.Range.Sentences(2))
        note.Range.Text = f"Footnote number {n} explains where these block counts were taken from."
    for p in body[20:23]:  # the same paragraph again and again
        p.Range.InsertAfter(" ")
    repeated = body[30].Range.Text
    for p in body[31:36]:
        p.Range.InsertBefore(repeated)
    box = d.Shapes.AddTextbox(1, 100, 200, 220, 60, body[40].Range)
    box.TextFrame.TextRange.Text = "A floating note that sits beside the text and is not part of any paragraph."
    header = d.Sections(d.Sections.Count).Headers(1)
    header.LinkToPrevious = False
    header.Range.Text = "HOSTEL RESOURCE PLANNER"
    table = d.Tables(1)
    for n in range(45):  # long enough to cross a page
        row = table.Rows.Add()
        row.Cells(1).Range.Text, row.Cells(2).Range.Text = f"item{n}", f"Meaning of item {n} in the block register"
    first = body[50].Range
    first.InsertBreak(3)  # continuous section breaks around two columns
    end = d.Range(first.End + 1500, first.End + 1500)
    end.InsertBreak(3)
    d.Range(first.End, first.End).Sections(1).PageSetup.TextColumns.SetCount(2)
