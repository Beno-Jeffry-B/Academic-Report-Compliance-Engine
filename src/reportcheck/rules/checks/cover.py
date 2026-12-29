from __future__ import annotations

import re

from ..base import CouldntCheck, Finding, check, where

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH_YEAR = re.compile(r"\b(jan(?=uary|\b)|feb(?=ruary|\b)|mar(?=ch|\b)|apr(?=il|\b)|may\b|jun(?=e|\b)|jul(?=y|\b)|aug(?=ust|\b)|"
                        r"sep(?=t|\b)|oct(?=ober|\b)|nov(?=ember|\b)|dec(?=ember|\b))[a-z]*\.?,?\s+(20\d{2})\b", re.I)
RANGE = re.compile(r"\b(20\d{2})\s*(?:-|–|—|to|/)\s*((?:20)?\d{2})\b", re.I)
ROLL = re.compile(r"\b([12]\d|3[0-5])[A-Z]{1,4}\d{2,4}\b")


def parse_batch(text: str) -> tuple[int, int] | None:
    m = RANGE.search(text or "")
    if not m:
        return None
    start, end = int(m.group(1)), int(m.group(2))
    return start, end if end > 100 else start // 100 * 100 + end


@check("batch_year")
def batch_year(doc):
    """The right batch cannot be known from the report alone, so it is compared with what the user
    entered, or failing that with the joining year in the roll number (a hint, never an error)."""
    paras = [p for p in doc.paragraphs if p.scope in ("cover", "front_matter")]
    found = []
    for p in paras:
        for m in RANGE.finditer(p.text):
            batch = parse_batch(m.group())
            if 2 <= batch[1] - batch[0] <= 6:  # a one-year range is an academic year, not a batch
                found.append((batch, p))
    if not found:
        raise CouldntCheck("The front pages do not state a batch such as \u201c2023 - 2028\u201d.")
    expected = parse_batch(doc.expected_batch) if doc.expected_batch else None
    roll = next((ROLL.search(p.text) for p in paras if ROLL.search(p.text)), None)
    if not expected and not roll:
        raise CouldntCheck("The report says {} - {}. Enter your batch when checking to confirm it.".format(*found[0][0]))
    for batch, p in found:
        shown = "{} - {}".format(*batch)
        if expected and batch != expected:
            yield Finding(f"The report says the batch is {shown}.", "{} - {}".format(*expected), where(doc, p))
        elif not expected and batch[0] % 100 != int(roll.group(1)):
            yield Finding(f"The report says the batch is {shown}, but roll number {roll.group()} means joining in 20{roll.group(1)}.",
                          f"A batch starting in 20{roll.group(1)}", where(doc, p), False)


def _dates(text):
    """[((2026, 11), "November 2026"), ...]"""
    return [((int(m.group(2)), MONTHS.index(m.group(1).lower()) + 1), " ".join(m.group().split()))
            for m in MONTH_YEAR.finditer(text)]


@check("front_dates_agree")
def front_dates_agree(doc):
    """The month and year printed on the cover and certificate pages, on a line of their own."""
    dates = [(*found[0], p) for p in doc.paragraphs
             if p.scope in ("cover", "front_matter") and len(p.text.strip()) <= 30 and (found := _dates(p.text))]
    if not dates:
        raise CouldntCheck("The front pages do not show a month and year such as \u201cNovember 2026\u201d.")
    work = max((d for p in doc.paragraphs if p.scope == "chapters" for d in _dates(p.text)), default=None)
    early = next((d for d in dates if work and d[0] < work[0]), None)
    if len({value for value, _, _ in dates}) > 1:
        shown = " and ".join(dict.fromkeys(
            f"\u201c{text}\u201d" + (f" on page {p.page} of the PDF" if p.page else "") for _, text, p in dates))
        hint = f" The chapters describe work done in {work[1]}, so {early[1]} looks like the wrong one." if early else ""
        yield Finding(f"The front pages show different dates: {shown}.{hint}", "The same month and year on every front page",
                      where(doc, (early or dates[0])[2]))
    elif early:
        yield Finding(f"The front page says {early[1]}, but the chapters mention {work[1]}, which is later.",
                      "The month and year the report is submitted", where(doc, early[2]), False)
