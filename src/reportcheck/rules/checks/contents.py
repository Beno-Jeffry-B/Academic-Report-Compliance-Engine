"""Table of contents, list of figures and list of tables against the real document."""
from __future__ import annotations

import re

from ..base import CouldntCheck, Finding, NothingToCheck, check, group, where


def _norm(text):
    return re.sub(r"[\W_]+", "", text).lower()


def _entries(doc, listing):
    found = [e for e in doc.toc if e.listing == listing]
    if not found and listing == "contents":
        raise CouldntCheck("No table of contents was found, or its lines do not end in a page number.")
    if not found:
        raise NothingToCheck(f"No list of {listing} was found.")
    return found


def _match(entries, doc):
    """Pairs entries with headings by title, using the number to separate repeated titles."""
    free = list(doc.headings)
    pairs, orphans = [], []
    for e in entries:
        same = [h for h in free if _norm(h.title) == _norm(e.title)]
        best = next((h for h in same if h.number == e.number), same[0] if same else None)
        if best:
            free.remove(best)
            pairs.append((e, best))
        else:
            orphans.append(e)
    return pairs, orphans, free


@check("contents_depth", max_level=int)
def contents_depth(doc, max_level):
    deep = [Finding(f"Contents lists \u201c{f'{e.number} {e.title}'.strip()}\u201d (level {e.level})",
                    "Only chapters and x.y sections in the contents", where(doc, e.paragraph))
            for e in _entries(doc, "contents") if e.level > max_level]
    return group(deep, "{n} contents lines are deeper than x.y")


@check("contents_match_headings", needs_chapters=True, max_level=int)
def contents_match_headings(doc, max_level):
    pairs, orphans, free = _match(_entries(doc, "contents"), doc)
    numbers, unknown, missing = [], [], []
    for e, h in pairs:
        if e.number and h.number and e.number != h.number:
            numbers.append(Finding(f"Contents says {e.number}, the heading says {h.number}", "The same number in both",
                                   where(doc, h), h.certain))
    for e in orphans:
        if e.level <= max_level:
            unknown.append(Finding(f"\u201c{f'{e.number} {e.title}'.strip()}\u201d is in the contents but no heading has that title",
                                   "The same wording in both", where(doc, e.paragraph), False))
    for h in free:
        if h.level <= max_level and h.role not in ("front", "contents") and h.title:
            missing.append(Finding(f"\u201c{h.display}\u201d is missing from the contents", "Every chapter and x.y section listed",
                                   where(doc, h), h.certain))
    return (group(numbers, "{n} contents lines have the wrong section number")
            + group(unknown, "{n} contents lines match no heading")
            + group(missing, "{n} headings are missing from the contents"))


def _page_finding(doc, title, listed, p):
    if not p.page:
        return None
    actual = doc.label_of(p.page)
    if actual is None or actual.lower() == listed.lower():
        return None
    return Finding(f"\u201c{title}\u201d is listed on page {listed} but is on page {actual}", f"Page {actual}", where(doc, p),
                   p.page_exact)


@check("contents_pages", needs_pdf=True)
def contents_pages(doc):
    pairs, _, _ = _match(_entries(doc, "contents"), doc)
    if not any(doc.label_of(h.paragraph.page) for _, h in pairs):
        raise CouldntCheck("No printed page numbers could be read next to the listed headings.")
    wrong = [f for e, h in pairs if (f := _page_finding(doc, h.display, e.page_label, h.paragraph))]
    return group(wrong, f"{{n}} of {len(pairs)} contents lines show the wrong page")


@check("list_pages", needs_pdf=True, kind=str)
def list_pages(doc, kind):
    entries = _entries(doc, f"{kind}s")
    by_number = {}
    for c in doc.captions:
        if c.kind == kind:
            by_number.setdefault(c.number, []).append(c)
    wrong, unknown, missing = [], [], []
    for e in entries:
        same = by_number.get(e.number, [])
        # a repeated number is reported by its own rule; here the title picks the right caption
        c = next((c for c in same if _norm(c.title) == _norm(e.title)), same[0] if same else None)
        if c is None:
            unknown.append(Finding(f"The list has {kind.title()} {e.number}, but no caption has that number",
                                   "Only figures and tables that exist", where(doc, e.paragraph), False))
            continue
        f = _page_finding(doc, f"{kind.title()} {c.number}", e.page_label, c.paragraph)
        if f:
            wrong.append(f)
    listed = {e.number for e in entries}
    for number, (c, *_) in by_number.items():
        if number not in listed and c.paragraph.scope == "chapters":
            missing.append(Finding(f"{kind.title()} {number} is missing from the list", f"Every {kind} listed",
                                   where(doc, c.paragraph), c.certain))
    return (group(wrong, f"{{n}} of {len(entries)} lines show the wrong page") + group(unknown, f"{{n}} lines match no {kind}")
            + group(missing, f"{{n}} {kind}s are missing from the list"))
