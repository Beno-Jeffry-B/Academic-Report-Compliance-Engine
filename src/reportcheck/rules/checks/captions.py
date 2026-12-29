"""Figure and table captions: present, named, placed, numbered and mentioned."""
from __future__ import annotations

import re

from ..base import Finding, NothingToCheck, check, quote, where

ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}
NUM = r"\d+(?:\.\d+)*"
NUMBERS = rf"{NUM}(?:\s*(?:,\s*and|,|and|&|to|-|–|or)\s*(?:(?:figure|fig\.?|table)\s*)?{NUM})*"
MENTION = re.compile(rf"\b(figures?|figs?\.?|tables?)\s*({NUMBERS})", re.I)
CUT_MENTION = re.compile(r"\b(figures?|figs?\.?|tables?)\s*$", re.I)


def to_int(number: str) -> int | None:
    if number.isdigit():
        return int(number)
    if number and all(c in ROMAN for c in number.lower()):
        v = [ROMAN[c] for c in number.lower()]
        return sum(-x if i + 1 < len(v) and x < v[i + 1] else x for i, x in enumerate(v))
    return None


def prose(doc):
    skip = {"caption", "toc", "heading", "empty", "code"}
    return [p for p in doc.paragraphs if p.kind not in skip and p.scope not in ("contents", "front_matter")]


def cut_mentions(doc) -> dict[int, object]:
    """index of a paragraph ending in "... as shown in Figure" -> the next one, starting "4.1, the ...".
    PDF-to-Word converters cut paragraphs like this at a line end."""
    texts = [p for p in doc.paragraphs if p.kind != "empty"]
    body = {p.index for p in prose(doc) if not p.in_table}  # neighbouring cells are not one sentence
    return {p.index: q for p, q in zip(texts, texts[1:]) if p.index in body and q.index in body
            and CUT_MENTION.search(p.text) and re.match(rf"\s*{NUM}", q.text)}


def mention_spans(doc) -> dict[int, list[tuple[int, int]]]:
    """index of a paragraph -> where references such as "Figure 2.1" or "Tables 3.1 and 3.2" stand in its text."""
    out = {p.index: [m.span() for m in MENTION.finditer(p.text)] for p in prose(doc)}
    for index, after in cut_mentions(doc).items():
        out[index].append(CUT_MENTION.search(doc.paragraphs[index].text).span())
        out[after.index].append(re.match(rf"\s*{NUMBERS}", after.text, re.I).span())
    return out


def mentions(doc) -> dict[tuple[str, str], object]:
    """(kind, number) -> first paragraph that mentions it. "Figures 2.1 to 2.3" counts for all three."""
    out, cut = {}, cut_mentions(doc)
    for p in prose(doc):
        text = f"{p.text} {cut[p.index].text}" if p.index in cut else p.text
        for m in MENTION.finditer(text):
            kind, before = "", None
            # "Figures 2.1 to 2.3 and Table 3.1": the word can change half way through
            for gap, number in re.findall(rf"(.*?)({NUM})", m.group()):
                word = re.search(r"fig|table", gap, re.I)
                if word:
                    kind, before = "table" if word.group().lower() == "table" else "figure", None
                if before and re.fullmatch(r"\s*(to|-|–)\s*", gap):
                    a, b = before.split("."), number.split(".")
                    if a[:-1] == b[:-1] and 0 < int(b[-1]) - int(a[-1]) < 30:
                        for n in range(int(a[-1]) + 1, int(b[-1])):
                            out.setdefault((kind, ".".join(a[:-1] + [str(n)])), p)
                out.setdefault((kind, number), p)
                before = number
    return out


def captions_of(doc, kind):
    found = [c for c in doc.captions if c.kind == kind and c.paragraph.scope not in ("contents", "front_matter", "appendix")]
    if not found:
        raise NothingToCheck(f"No {kind} captions were found.")
    return found


@check("caption_missing")
def caption_missing(doc):
    scopes = ("chapters",) if doc.chapters else ("chapters", "cover")
    figures = [p for p in doc.uncaptioned_figures if p.scope in scopes]
    tables = [t for t in doc.uncaptioned_tables if t.scope in scopes]
    if not (figures or tables or doc.captions):
        raise NothingToCheck("No figures or tables were found.")
    # Pictures that float can have their caption anywhere, so those stay warnings.
    for p in figures:
        sure = hasattr(p, "images") and not any(i.floating or i.kind == "shapes" for i in p.images)
        above = next((q for q in reversed(doc.paragraphs[:p.index]) if q.text.strip()), None)
        yield Finding("This picture has no numbered caption.", "A caption such as \u201cFigure 2.1 Title\u201d below it",
                      where(doc, p, f"The picture after: {quote(above.visible_text, length=70)}" if above else "(picture)"), sure and doc.structure_certain)
    for t in tables:
        yield Finding("This table has no numbered caption.", "A caption such as \u201cTable 2.1 Title\u201d above it",
                      where(doc, t), doc.structure_certain)


@check("caption_label")
def caption_label(doc):
    if not doc.captions:
        raise NothingToCheck("No captions were found.")
    for c in doc.captions:
        if c.kind == "other":
            yield Finding(f"This picture is called \u201c{c.label} {c.number}\u201d.", f"\u201cFigure {c.number}\u201d",
                          where(doc, c.paragraph), c.certain and c.target == "figure")
        elif c.target and c.target != c.kind:
            # A picture of a table may be meant as a table: a person decides.
            yield Finding(f"\u201c{c.label} {c.number}\u201d is the caption of a {c.target}.",
                          f"\u201c{c.target.title()} {c.number}\u201d", where(doc, c.paragraph), False)


@check("caption_position", figure=str, table=str)
def caption_position(doc, figure, table):
    expected = {"figure": figure, "table": table}
    placed = [c for c in doc.captions if c.target and c.placement]
    if not placed:
        raise NothingToCheck("No captions next to a figure or table were found.")
    for c in placed:
        if c.kind in expected and c.kind != c.target:
            continue  # wrong word, reported by caption_label
        if c.placement != expected[c.target]:
            noun = "picture" if c.target == "figure" else "table"
            floating = any(i.floating for p in doc.paragraphs[max(0, c.paragraph.index - 2):c.paragraph.index + 3]
                           for i in p.images)
            yield Finding(f"The caption of {c.label} {c.number} is {c.placement} the {noun}.", f"The caption {expected[c.target]} the {noun}",
                          where(doc, c.paragraph), c.certain and not floating)


def sequence_findings(doc, items, noun):
    """items: (number, paragraph, certain). Checks the chapter part, repeats and gaps."""
    seen, last = {}, {}
    for number, p, certain in items:
        chapter = p.heading
        chapter = next((h for h in reversed(doc.headings)
                        if h.level == 1 and h.paragraph.index <= p.index), None) if chapter else None
        if not re.fullmatch(r"\d+\.\d+", number):
            continue  # wrong format has its own rule
        major, minor = map(int, number.split("."))
        if number in seen:
            yield Finding(f"The number {noun} {number} is used twice. This is the second one.", "A different number for each", where(doc, p), certain)
            continue
        seen[number] = p
        actual = to_int(chapter.number) if chapter and chapter.role == "chapter" else None
        if actual and actual != major:
            yield Finding(f"{noun} {number} is in chapter {actual}.", f"A number starting with {actual}, such as {actual}.1",
                          where(doc, p), certain and chapter.certain)
        want = last.get(major, 0) + 1
        if minor != want:
            yield Finding(f"{noun} {number} comes where {major}.{want} should be.", f"{noun} {major}.{want}",
                          where(doc, p), certain)
        last[major] = minor


@check("caption_sequence", kind=str)
def caption_sequence(doc, kind):
    items = [(c.number, c.paragraph, c.certain) for c in captions_of(doc, kind)]
    return sequence_findings(doc, items, kind.title())


@check("caption_number_format", kind=str)
def caption_number_format(doc, kind):
    for c in captions_of(doc, kind):
        if not re.fullmatch(r"\d+\.\d+", c.number):
            chapter = c.number.split(".")[0] if "." in c.number else "2"
            yield Finding(f"\u201c{kind.title()} {c.number}\u201d is not a chapter number and a count.", f"A number such as {kind.title()} {chapter}.1",
                          where(doc, c.paragraph), c.certain)


@check("caption_mentioned", kind=str)
def caption_mentioned(doc, kind):
    said, done = mentions(doc), set()
    for c in captions_of(doc, kind):
        if (kind, c.number) not in said and c.number not in done:
            done.add(c.number)
            yield Finding(f"{kind.title()} {c.number} is never mentioned in the text.",
                          "A sentence in the text that gives its number", where(doc, c.paragraph), c.certain)


@check("mention_exists")
def mention_exists(doc):
    said = mentions(doc)
    if not said:
        raise NothingToCheck("The text does not mention any figure or table by number.")
    have = {(c.kind if c.kind != "other" else "figure", c.number) for c in doc.captions}
    for (kind, number), p in said.items():
        if (kind, number) not in have:
            yield Finding(f"The text mentions {kind.title()} {number}, but no caption has that number.",
                          "A number that exists in this report", where(doc, p, quote(p.text, number)), False, number)
