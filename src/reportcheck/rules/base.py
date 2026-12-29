"""What a check receives and returns.

Severity (settles the gap in DESIGN.md)
    error    a rule is broken and the program measured it directly
    warning  a rule is probably broken, or is advice; a person should look
Certainty
    exact     read straight from the file
    inferred  depends on something the program worked out
The engine turns every inferred error into a warning, so no check can break that promise.

Outcome of a rule
    passed | failed | couldnt_check (with a reason) | nothing_to_check (e.g. no equations)
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..reader.model import Document, Heading, Paragraph, Table


@dataclass
class Location:
    page: int | None = None  # position in the PDF, 1-based
    page_label: str | None = None  # number printed on that page
    page_exact: bool = False
    section: str = ""
    paragraph: int | None = None
    snippet: str = ""

    @property
    def text(self) -> str:
        parts = []
        if self.page:
            shown = f"page {self.page_label}" if self.page_label else f"page {self.page} of the PDF"
            if self.page_label and self.page_label != str(self.page):
                shown += f" (page {self.page} of the PDF)"
            parts.append(shown if self.page_exact else f"about {shown}")
        if self.section:
            parts.append(f"section \u201c{self.section}\u201d")
        return ", ".join(parts) or "whole report"


@dataclass
class Finding:
    observed: str
    expected: str
    location: Location = field(default_factory=Location)
    certain: bool = True
    mark: str = ""  # the exact words at fault, highlighted in the quoted text
    fix: str = ""  # filled from the rulebook when empty
    rule_id: str = ""
    severity: str = ""
    source: str = "code"
    details: list[str] = field(default_factory=list)  # every case, when one cause was grouped

    @property
    def certainty(self) -> str:
        return "exact" if self.certain else "inferred"


def group(findings: list[Finding], summary: str, more_than=3, examples=3) -> list[Finding]:
    """One mistake, such as contents that were never updated, can break dozens of lines. Above a few,
    they become one finding with a count, some examples and the full list in details.
    summary may use {n}. Measured and inferred findings are never mixed."""
    out = []
    for certain in (True, False):
        same = [f for f in findings if f.certain is certain]
        if len(same) <= more_than:
            out += same
            continue
        seen = [f.observed for f in same]
        expected = same[0].expected if len({f.expected for f in same}) == 1 else "The right number on each of these"
        out.append(Finding(f"{summary.format(n=len(same))}, for example: {'; '.join(seen[:examples])}", expected,
                           same[0].location, certain, details=seen))
    return out


class CouldntCheck(Exception):
    """Raised by a check that lacks what it needs. The message is shown to the student."""


class NothingToCheck(Exception):
    """Raised when the document has none of the things the rule is about."""


@dataclass
class Check:
    run: Callable
    params: dict  # name -> type(s)
    needs_pdf: bool
    needs_chapters: bool
    needs_original: bool  # reads spacing or margins, which a PDF-to-Word converter makes up


REGISTRY: dict[str, Check] = {}


def check(name: str, *, needs_pdf=False, needs_chapters=False, needs_original=False, **params):
    def register(fn):
        REGISTRY[name] = Check(fn, params, needs_pdf, needs_chapters, needs_original)
        return fn
    return register


def quote(text: str, mark: str = "", before=30, length=110) -> str:
    """A short piece of the paragraph that shows the words at fault, not just how the paragraph starts."""
    text, mark = " ".join(text.split()), " ".join(mark.split())
    at = text.find(mark) if mark else 0
    start = max(0, at - before) if at > before else 0
    if start:
        start = text.find(" ", start) + 1 or start  # begin at a whole word
    return ("\u2026" if start else "") + text[start:start + length] + ("\u2026" if len(text) > start + length else "")


def where(doc: Document, item: Paragraph | Table | Heading | None, snippet: str | None = None) -> Location:
    if item is None:
        return Location()
    p = item.paragraph if isinstance(item, Heading) else item
    text = snippet
    if isinstance(p, Table):
        text = text or f"The table whose first row is: {' | '.join(c for c in (p.rows[0] if p.rows else []) if c)[:60]}"
        first = p.paragraphs[0] if p.paragraphs else None
        index, exact = (first.index if first else None), any(q.page_exact for q in p.paragraphs)
    else:
        index, exact = p.index, p.page_exact
        text = text if text is not None else p.visible_text
    return Location(p.page, doc.label_of(p.page), exact, p.heading.display if p.heading else "", index,
                    quote(text) if snippet is None else " ".join(text.split()))
