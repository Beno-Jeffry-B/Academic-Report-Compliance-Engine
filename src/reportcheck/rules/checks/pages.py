"""Everything that needs to know what is on which page."""
from __future__ import annotations

import re

from ..base import CouldntCheck, Finding, Location, check, group, where
from .captions import to_int


def _page_location(doc, number):
    return Location(number, doc.label_of(number), True)


def _spans(doc):
    """Pages of each top-level section: heading -> (first, last)."""
    tops = [h for h in doc.headings if h.level == 1]
    out = []
    for i, h in enumerate(tops):
        end = tops[i + 1].paragraph.index if i + 1 < len(tops) else len(doc.paragraphs)
        pages = [n for p in doc.paragraphs[h.paragraph.index:end] if p.page for n in (p.page, p.end_page or p.page)]
        if h.paragraph.page:
            out.append((h, h.paragraph.page, max(pages)))
    return out


@check("page_numbers_present")
def page_numbers_present(doc):
    if doc.pages and doc.alignment.verdict != "mismatch":
        if any(p.label for p in doc.pages):
            return []
        # Numbers drawn in an unusual place could be missed, so ask the Word file too.
    if any(s.has_page_field for s in doc.sections):
        return []
    return [Finding("No page has a page number.", "A page number on every page after the cover", Location(),
                    not (doc.pages and any(p.label for p in doc.pages)))]


@check("front_pages_roman", needs_pdf=True, sections=list)
def front_pages_roman(doc, sections):
    front = [h for h in doc.headings if h.role == "front" and h.paragraph.page
             and any(h.title.lower().startswith(s) for s in sections)]
    if not front:
        raise CouldntCheck("None of these sections were found: " + ", ".join(sections) + ".")
    if not any(p.label for p in doc.pages):
        raise CouldntCheck("No printed page numbers could be read from the PDF.")
    for h in front:
        label = doc.label_of(h.paragraph.page)
        if label is None:
            yield Finding(f"No page number on the {h.title.title()} page", "A small roman number (i, ii, iii)", where(doc, h), False)
        elif not re.fullmatch(r"[ivxl]+", label):
            yield Finding(f"The {h.title.title()} page is numbered {label}.", "A small roman number (i, ii, iii)", where(doc, h))


def _roman_ending(doc, first):
    """Pages from the References on that continue the front matter's roman numbers (ii, then iii)."""
    refs = doc.find_heading("references")
    if not refs or not refs.paragraph.page:
        return set()
    front = [to_int(p.label) for p in doc.pages[:first - 1] if p.label and re.fullmatch(r"[ivxl]+", p.label)]
    want, out = max(front, default=0) + 1, set()
    for p in doc.pages[refs.paragraph.page - 1:]:
        if p.label is None or not re.fullmatch(r"[ivxl]+", p.label) or to_int(p.label) != want:
            break
        out.add(p.number)
        want += 1
    return out


@check("body_pages_sequence", needs_pdf=True, needs_chapters=True, roman_references=bool)
def body_pages_sequence(doc, roman_references):
    first = doc.chapters[0].paragraph.page
    if not first:
        raise CouldntCheck("The first chapter could not be found in the PDF.")
    pages = doc.pages[first - 1:]
    if not any(p.label for p in pages):
        raise CouldntCheck("No printed page numbers could be read from the chapters in the PDF.")
    missing = [p.number for p in pages if p.label is None]
    if missing:
        yield Finding(f"No page number found on PDF page{'s' if len(missing) > 1 else ''} {', '.join(map(str, missing[:8]))}",
                      "A number on every page", _page_location(doc, missing[0]), False)
    offset, not_numbers = 0, []
    allowed = _roman_ending(doc, first) if roman_references else set()
    for i, p in enumerate(pages):
        if p.label is None or p.number in allowed:
            continue
        want = i + 1 + offset
        if not p.label.isdigit():
            not_numbers.append(Finding(f"Page is numbered {p.label}", f"{want}", _page_location(doc, p.number)))
        elif int(p.label) != want:
            yield Finding(f"Page is numbered {p.label}", "1, because this is the first page of Chapter 1" if i == 0 else
                          f"{want}, following the page before", _page_location(doc, p.number))
            offset += int(p.label) - want
    yield from group(not_numbers, "{n} chapter pages are not numbered 1, 2, 3")


@check("section_max_pages", needs_pdf=True, sections=list, max_pages=int)
def section_max_pages(doc, sections, max_pages):
    found = [(h, a, b) for h, a, b in _spans(doc) if any(h.title.lower().startswith(s) for s in sections)]
    if not found:
        raise CouldntCheck("None of these sections were found: " + ", ".join(sections) + ".")
    for h, first, last in found:
        if last - first + 1 > max_pages:
            yield Finding(f"The {h.title.title()} is {last - first + 1} pages long.", f"{max_pages} page at most", where(doc, h), h.paragraph.page_exact)


@check("chapter_min_pages", needs_pdf=True, needs_chapters=True, min_pages=int)
def chapter_min_pages(doc, min_pages):
    for h, first, last in _spans(doc):
        if h.role == "chapter" and last - first + 1 < min_pages:
            n = last - first + 1
            yield Finding(f"Chapter {h.number or h.title} is only {n} page{'s' if n > 1 else ''} long.", f"At least {min_pages} pages", where(doc, h),
                          h.paragraph.page_exact)


@check("report_length", needs_pdf=True, needs_chapters=True, min_pages=int, max_pages=int)
def report_length(doc, min_pages, max_pages):
    first = doc.chapters[0].paragraph.page
    if not first:
        raise CouldntCheck("The first chapter could not be found in the PDF.")
    n = len(doc.pages) - first + 1
    if not min_pages <= n <= max_pages:
        yield Finding(f"The report is {n} pages long, counted from Chapter 1 to the end.", f"{min_pages} to {max_pages} pages")
