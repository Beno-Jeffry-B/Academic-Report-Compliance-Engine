"""Export .docx files to PDF with the locally installed Microsoft Word (Windows only).

Usage: python tools/word_to_pdf.py in.docx out.pdf [in2.docx out2.pdf ...]

A development helper, not part of the checker: students export the PDF themselves.
Opens a private Word instance read-only and never saves the Word file.
"""
import sys
from pathlib import Path


def export(pairs):
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        for src, dst in pairs:
            doc = word.Documents.Open(str(Path(src).resolve()), ReadOnly=True, AddToRecentFiles=False)
            try:
                doc.ExportAsFixedFormat(str(Path(dst).resolve()), 17)
            finally:
                doc.Close(False)
    finally:
        word.Quit(0)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or len(args) % 2:
        sys.exit(__doc__)
    export(list(zip(args[::2], args[1::2])))
