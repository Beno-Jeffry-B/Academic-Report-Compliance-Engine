from __future__ import annotations

import re

from ..base import CouldntCheck, Finding, check, group, quote, where

CITATION = re.compile(r"(?<![\w\])])\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\]")
MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|"
         r"nov(?:ember)?|dec(?:ember)?)\.?\s+(?:19|20)\d{2}\)")
AUTHOR_YEAR = re.compile(rf"\((?!(?i:{MONTH}))" r"[A-Z][A-Za-z.&\s]+,?\s+(?:19|20)\d{2}[a-z]?\)")


def _entries(doc):
    """number -> paragraph. Unnumbered paragraphs continue the entry above them."""
    out, auto = {}, 0
    for p in doc.paragraphs:
        if p.scope != "references" or p.kind in ("heading", "empty"):
            continue
        m = re.match(r"^\[?(\d{1,3})[\].)]\s*", p.visible_text)
        if m:
            out[int(m.group(1))] = p
        elif p.list_format and p.list_format != "bullet":
            auto += 1
            out[auto] = p
    return out


@check("references_section", needs_chapters=True)
def references_section(doc):
    refs = [h for h in doc.headings if h.role == "references"]
    if not refs:
        yield Finding("There is no References or Bibliography heading.", "A References section at the end of the report")
        return
    after = [h for h in doc.headings if h.level == 1 and h.role in ("chapter", "conclusion")
             and h.paragraph.index > refs[-1].paragraph.index]
    if after:
        yield Finding(f"\u201c{after[0].display}\u201d comes after the References", "References after the last chapter",
                      where(doc, refs[-1]), False)


@check("citations_match", needs_chapters=True)
def citations_match(doc):
    if not doc.find_heading("references"):
        raise CouldntCheck("No References section was found to compare with.")
    entries = _entries(doc)
    cited, author_year = {}, 0
    for p in doc.paragraphs:
        if p.scope != "chapters" or p.kind not in ("text", "list", "caption"):
            continue
        author_year += len(AUTHOR_YEAR.findall(p.text))
        for m in CITATION.finditer(p.text):
            parts = [int(n) for n in re.findall(r"\d+", m.group(1))]
            if 0 in parts:
                continue  # an interval such as [0, 1]
            if re.fullmatch(r"\d+\s*[–-]\s*\d+", m.group(1)) and parts[0] < parts[1] < parts[0] + 30:
                parts = range(parts[0], parts[1] + 1)
            for n in parts:
                cited.setdefault(n, p)
    if not entries:
        raise CouldntCheck("The references are not numbered like [1], so they cannot be matched to the text.")
    if not cited:
        if author_year:
            raise CouldntCheck("The text cites by author and year. This version only matches numbers like [1].")
        yield Finding(f"{len(entries)} references are listed, but the text never refers to any of them with [1], [2] and so on.",
                      "Each source cited in the text where it was used", where(doc, doc.find_heading("references")), False)
        return
    for n in sorted(set(cited) - set(entries)):
        yield Finding(f"The text cites [{n}], but the list has no entry {n}.", "Every cited source in the References",
                      where(doc, cited[n], quote(cited[n].text, str(n))), False)
    unused = [Finding(f"Reference [{n}] is never cited in the text", "Every listed source cited in the text",
                      where(doc, entries[n]), False) for n in sorted(set(entries) - set(cited))]
    yield from group(unused, f"{{n}} of {len(entries)} references are never cited in the text")
