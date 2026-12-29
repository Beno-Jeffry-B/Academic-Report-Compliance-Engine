"""How chapters are written: opening, ending, bullets, emphasis, voice."""
from __future__ import annotations

import re

from ...reader.model import Paragraph
from ..base import CouldntCheck, Finding, NothingToCheck, check, quote, where
from .captions import mention_spans

NAMES = {"heading": "a heading", "figure": "a picture", "caption": "a caption", "list": "a list", "code": "code",
         "equation": "an equation", "table": "a table"}
# "Phase I" and "I/O" are not the pronoun
PRONOUN = re.compile(r"(?<![/&\w])(?<!phase )(?<!type )(?<!part )(?<!class )(?<!level )(?<!stage )(?<!unit )(?<!schedule )"
                     r"(?<!semester )(?<!section )(?<!category )(?<!article )(?<!module )(?<!volume )(?<!group )(?<!appendix )"
                     r"(?:(?-i:I)(?:['\u2019](?:m|ve|d|ll))?(?![/&\w.)\-])|(?:we|our|my)(?:['\u2019](?:re|ve|d|ll))?(?![\w\-]))", re.I)
QUOTED = re.compile(r"\u201c[^\u201d]*\u201d|\"[^\"]*\"")


def _chapter_blocks(doc):
    """(chapter heading, its non-empty blocks) for every chapter and the conclusion."""
    tops = [h for h in doc.headings if h.level == 1]
    for h in tops:
        if h.role in ("chapter", "conclusion"):
            blocks = [b for b in doc.blocks if b.heading is not None and _top(tops, b) is h
                      and not (isinstance(b, Paragraph) and (b.kind == "empty" or b.heading is h and b.kind == "heading"))]
            yield h, blocks


def _top(tops, block):
    index = block.index if isinstance(block, Paragraph) else (block.paragraphs[0].index if block.paragraphs else -1)
    return next((h for h in reversed(tops) if h.paragraph.index <= index), None)


def _kind(block):
    return block.kind if isinstance(block, Paragraph) else "table"


@check("chapter_opens_with_text", needs_chapters=True)
def chapter_opens_with_text(doc):
    for h, blocks in _chapter_blocks(doc):
        if h.role == "chapter" and (not blocks or _kind(blocks[0]) != "text"):
            what = NAMES.get(_kind(blocks[0]), "something else") if blocks else "nothing"
            yield Finding(f"Chapter {h.number or h.title} starts with {what}, not a paragraph.", "A paragraph that introduces the chapter", where(doc, h))


@check("chapter_ends_with_text", needs_chapters=True)
def chapter_ends_with_text(doc):
    for h, blocks in _chapter_blocks(doc):
        if h.role == "chapter" and blocks and _kind(blocks[-1]) not in ("text", "list"):
            yield Finding(f"Chapter {h.number or h.title} ends with {NAMES.get(_kind(blocks[-1]), 'something else')}, not a paragraph.",
                          "A closing paragraph", where(doc, blocks[-1]))


@check("no_bullets")
def no_bullets(doc):
    scopes = ("chapters",) if doc.chapters else ("chapters", "cover")
    group = []
    items = [b for b in doc.blocks if isinstance(b, Paragraph) and b.kind != "empty" and b.scope in scopes]
    if not items:
        raise CouldntCheck("No body text was found.")
    for b in items + [None]:
        bullet = b is not None and b.kind == "list" and b.list_format in ("bullet", None)
        if bullet:
            group.append(b)
        elif group:
            certain = all(p.list_format == "bullet" for p in group) and doc.structure_certain
            yield Finding(f"This is a bullet list ({len(group)} item{'s' if len(group) > 1 else ''}).", "Sentences in a paragraph",
                          where(doc, group[0]), certain)
            group = []


def _outside(run_start, text, spans):
    """The longest part of a run that is not inside any of the spans."""
    parts, part = [], ""
    for i, c in enumerate(text, run_start):
        if any(a <= i < b for a, b in spans):
            parts, part = parts + [part], ""
        else:
            part += c
    return max(parts + [part], key=len)


@check("no_emphasis", allow_references=bool)
def no_emphasis(doc, allow_references):
    spans = mention_spans(doc) if allow_references else {}
    paras = [p for p in doc.body_text() if p.is_prose]
    if not paras:
        raise CouldntCheck("No full body paragraphs were found.")
    for p in paras:
        for name in ("bold", "italic"):
            marked, start = [], 0
            for r in p.runs:
                text = _outside(start, r.text, spans.get(p.index, ())) if getattr(r, name) else ""
                start += len(r.text)
                if sum(c.isalnum() for c in text) > 2:
                    marked.append(text.strip())
            if marked:
                yield Finding(f"Some words in this paragraph are {name}.", "Plain text",
                              where(doc, p, quote(p.text, marked[0])), doc.structure_certain, marked[0])


@check("no_first_person")
def no_first_person(doc):
    paras = [p for p in doc.blocks if isinstance(p, Paragraph) and p.kind in ("text", "list")
             and p.scope in (("chapters",) if doc.chapters else ("chapters", "cover"))]
    if not paras:
        raise CouldntCheck("No body text was found.")
    for p in paras:
        text = QUOTED.sub(lambda m: " " * len(m.group()), p.text)
        found = list(PRONOUN.finditer(text))
        if found:
            m = found[0]
            around = p.text[max(0, m.start() - 25):m.end() + 60]
            words = ", ".join(dict.fromkeys(f"\u201c{x.group()}\u201d" for x in found))
            yield Finding(f"This paragraph uses {words}.", "\u201cThe system was built\u201d, not \u201cwe built the system\u201d",
                          where(doc, p, f"…{around}…"), False, m.group())


@check("conclusion_unnumbered")
def conclusion_unnumbered(doc):
    found = [h for h in doc.headings if h.role == "conclusion"]
    if not found:
        raise NothingToCheck("No Conclusion heading was found.")
    for h in found:
        if h.number:
            shown = f"CHAPTER {h.number}" if h.says_chapter else h.number
            yield Finding(f"The Conclusion is numbered \u201c{shown}\u201d.", "\u201cCONCLUSION\u201d with no number", where(doc, h), h.certain)
