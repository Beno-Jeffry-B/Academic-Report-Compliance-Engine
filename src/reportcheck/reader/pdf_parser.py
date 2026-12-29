"""Words and printed page numbers from the PDF the student exported from Word."""
from __future__ import annotations

import re

import pymupdf

from .errors import ReaderError
from .model import PdfPage

LABEL = re.compile(r"^\W*(?:page\s*)?(\d{1,3}|[ivxl]{1,7}|[IVXL]{1,7})(?:\s*(?:of|/)\s*\d+)?\W*$", re.I)


def _line_label(words) -> str | None:
    """words: (x0, text) of one line. The page number, when the line holds nothing else."""
    m = LABEL.match(" ".join(t for _, t in sorted(words)))
    return m.group(1) if m else None


def _labels_near_the_edge(pages):
    """The first section's margin can be wrong for the rest of the report (a cover, a converted file).
    So when no number was found at all, look for a line within an inch of the edge that is only a number."""
    for page in pages:
        lines = {}
        for word in page.words:
            if word[1] >= page.height - 72 or word[3] <= 72:
                lines.setdefault(round(word[3] / 4), []).append(word)
        for _, line in sorted(lines.items(), reverse=True):
            page.label = _line_label([(w[0], w[4]) for w in line])
            if page.label:
                page.words = [w for w in page.words if w not in line]
                break


def parse_pdf(path, top_margin_in=1.0, bottom_margin_in=1.0) -> list[PdfPage]:
    """Anything lying wholly inside the top or bottom margin is header/footer, as in Word itself."""
    try:
        pdf = pymupdf.open(path)
    except Exception as e:
        raise ReaderError("The PDF could not be opened. Export it again from Word.") from e
    if not pdf.is_pdf or pdf.needs_pass:
        raise ReaderError("The PDF is password protected or not a PDF. Export it again from Word.")
    pages, total = [], 0
    for page in pdf:
        height = page.rect.height
        top, bottom = top_margin_in * 72, height - bottom_margin_in * 72
        body, edge = [], {}
        for x0, y0, x1, y1, text, *_ in page.get_text("words"):
            if y1 <= top + 1 or y0 >= bottom - 1:
                edge.setdefault(round(y1 / 4), []).append((x0, text))
            else:
                body.append((x0, y0, x1, y1, text))
        label = None
        for _, line in sorted(edge.items(), reverse=True):  # footer first
            label = _line_label(line)
            if label:
                break
        total += len(body)
        pages.append(PdfPage(page.number + 1, page.rect.width, height, body, label))
    if not any(p.label for p in pages):
        _labels_near_the_edge(pages)
    if total < 20:
        raise ReaderError("The PDF has no readable text (a scan?). Export it from Word instead of scanning.")
    return pages
