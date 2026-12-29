"""Equations typed with Word's equation tool (or MathType). Pictures of equations cannot be seen."""
from __future__ import annotations

import re

from ..base import Finding, NothingToCheck, check, where
from .captions import prose, sequence_findings


def _equations(doc, numbered=False):
    found = [e for e in doc.equations if e.paragraph.scope in ("chapters", "cover") and (e.number or not numbered)]
    if not found:
        raise NothingToCheck("No numbered equations were found." if numbered else
                             "No equations made with Word's equation tool were found.")
    return found


@check("equation_numbered")
def equation_numbered(doc):
    for e in _equations(doc):
        loc = where(doc, e.paragraph, e.paragraph.text.strip() or e.paragraph.math.strip() or "(equation)")
        if e.number is None:
            yield Finding("This equation has no number.", "A number such as (2.3) on the same line", loc, e.certain)
        elif not e.same_line:
            yield Finding(f"The number ({e.number}) is on the line below the equation.", "The number on the same line as the equation",
                          loc, e.certain)


@check("equation_number_right")
def equation_number_right(doc):
    for e in (e for e in _equations(doc, numbered=True) if e.same_line):
        if e.right_aligned:
            continue
        in_pdf = _right_edge(doc, e)
        if in_pdf:
            continue
        # Without the PDF, spaces or a plain tab might still land in the right place.
        yield Finding(f"The number ({e.number}) is not at the right margin.", "The number lined up with the right margin",
                      where(doc, e.paragraph, f"equation ({e.number})"), e.certain and in_pdf is False)


def _right_edge(doc, e):
    """True/False when the PDF shows where the number sits, None when it does not."""
    if not doc.pages or not e.paragraph.page:
        return None
    page = doc.pages[e.paragraph.page - 1]
    ends = [x1 for _, _, x1, _, t in page.words if t.replace(" ", "").endswith(f"({e.number})")]
    if len(ends) != 1 or not doc.sections:
        return None
    return ends[0] >= page.width - doc.sections[0].margins[1] * 72 - 12


@check("equation_sequence")
def equation_sequence(doc):
    items = [(e.number, e.paragraph, e.certain) for e in _equations(doc, numbered=True)]
    for number, p, certain in items:
        if not re.fullmatch(r"\d+\.\d+", number):
            yield Finding(f"The equation number ({number}) is not a chapter number and a count.", "A number such as (2.3)", where(doc, p), certain)
    yield from sequence_findings(doc, items, "Equation")


@check("equation_mentioned")
def equation_mentioned(doc):
    texts = [p.text for p in prose(doc) if p.kind not in ("equation", "equation_number")]
    for number in dict.fromkeys(e.number for e in _equations(doc, numbered=True)):
        said = re.compile(rf"\(\s*{re.escape(number)}\s*\)|\b(?:equations?|eqn?s?\.?)\s*{re.escape(number)}(?![\d.]*\d)", re.I)
        if not any(said.search(t) for t in texts):
            e = next(e for e in doc.equations if e.number == number)
            yield Finding(f"Equation ({number}) is never mentioned in the text.", "A sentence in the text that gives its number",
                          where(doc, e.paragraph, f"equation ({number})"), e.certain)
