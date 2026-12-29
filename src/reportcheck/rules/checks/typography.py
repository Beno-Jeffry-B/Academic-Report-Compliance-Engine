"""Fonts, alignment and spacing. Values are read exactly; "normal" is what most of the text uses."""
from __future__ import annotations

import re
from collections import Counter

from ..base import CouldntCheck, Finding, check, quote, where

IGNORED_FONTS = re.compile(r"symbol|wingdings|webdings|cambria math|emoji|dingbat", re.I)


def _letters(text):
    return sum(c.isalnum() for c in text)


def _main_value(counts: Counter, what: str):
    if not counts:
        raise CouldntCheck("No body paragraphs were found to compare.")
    return counts.most_common(1)[0][0]


def _merge(doc, paras, observe, expected, certain=True):
    """One finding per run of neighbouring paragraphs with the same problem.
    observe(paragraph) -> None, or (what is wrong, the words at fault or "" for the whole paragraph)."""
    out, last, count = [], None, 0
    for p in paras + [None]:
        seen = observe(p) if p is not None else None
        if seen and last and seen[0] == last:
            count += 1
            continue
        if last and count:
            out[-1].observed += (f" The next {count} paragraphs have the same problem." if count > 1 else
                                 " The next paragraph has the same problem.")
        last, count = None, 0
        if seen:
            out.append(Finding(seen[0], expected, where(doc, p, quote(p.visible_text, seen[1])), certain, seen[1]))
            last = seen[0]
    return out


def _odd_runs(p, is_odd, name):
    """-> (sentence, first odd words). name: what the odd runs have, such as "in Georgia"."""
    odd = [r for r in p.runs if is_odd(r) and _letters(r.text) >= 2]
    if not odd:
        return None
    whole = _letters("".join(r.text for r in odd)) >= 0.9 * _letters(p.text)
    names = " and ".join(dict.fromkeys(name(r) for r in odd))
    what = "This heading" if p.kind == "heading" else "This paragraph" if p.kind == "text" else "This text"
    return (f"{what} is {names}." if whole else f"Some words here are {names}."), "" if whole else odd[0].text.strip()


def _long_body(doc, min_chars):
    return [p for p in doc.body_text() if len(p.text.strip()) >= min_chars and not p.in_table]


def _font_paragraphs(doc):
    skip = ("cover",) if doc.chapters else ()
    return [p for p in doc.paragraphs
            if p.scope not in skip and p.kind not in ("empty", "code", "equation", "figure", "equation_number")]


@check("font_family_consistent")
def font_family_consistent(doc):
    paras = _font_paragraphs(doc)
    counts = Counter()
    for p in paras:
        for r in p.runs:
            if r.font and not IGNORED_FONTS.search(r.font):
                counts[r.font] += _letters(r.text)
    main = _main_value(+counts, "font")

    def observe(p):
        return _odd_runs(p, lambda r: r.font and r.font != main and not IGNORED_FONTS.search(r.font), lambda r: f"in {r.font}")

    return _merge(doc, paras, observe, f"{main}, the font used in most of this report")


@check("font_family_expected", family=str)
def font_family_expected(doc, family):
    counts = Counter()
    for p in doc.body_text():
        for r in p.runs:
            if r.font:
                counts[r.font] += _letters(r.text)
    main = _main_value(+counts, "font")
    if main.lower() != family.lower():
        yield Finding(f"Most of the report is written in {main}.", family)


@check("font_size_consistent")
def font_size_consistent(doc):
    paras = [p for p in doc.body_text() if p.is_prose]
    counts = Counter()
    for p in paras:
        for r in p.runs:
            counts[r.size] += _letters(r.text)
    main = _main_value(+counts, "size")

    def observe(p):
        return _odd_runs(p, lambda r: r.size != main, lambda r: f"{r.size:g} pt")

    findings = _merge(doc, paras, observe, f"{main:g} pt, the size used in most body text", doc.structure_certain)
    kinds = {1: "chapter", 2: "x.y", 3: "x.y.z"}
    for level in (1, 2, 3):
        heads = [h for h in doc.headings if h.level == level and h.role not in ("front", "contents") and h.paragraph.runs]
        sizes = Counter(max(r.size for r in h.paragraph.runs) for h in heads)
        if len(heads) < 3 or sizes.most_common(1)[0][1] <= len(heads) / 2:
            continue
        usual = sizes.most_common(1)[0][0]
        for h in heads:
            size = max(r.size for r in h.paragraph.runs)
            if size != usual:
                findings.append(Finding(f"This heading is {size:g} pt.", f"{usual:g} pt, like most {kinds[level]} headings",
                                        where(doc, h), h.certain))
    return findings


@check("alignment", needs_original=True, expected=str, min_chars=int)
def alignment(doc, expected, min_chars):
    paras = _long_body(doc, min_chars)
    if not paras:
        raise CouldntCheck("No full body paragraphs were found.")
    names = {"justify": "justified (straight on both sides)", "left": "left aligned (ragged on the right)",
             "center": "centred", "right": "right aligned"}
    want = names.get(expected, expected)
    return _merge(doc, paras, lambda p: None if p.align == expected else (f"This paragraph is {names.get(p.align, p.align)}.", ""),
                  want[0].upper() + want[1:], doc.structure_certain)


@check("line_spacing_consistent", needs_original=True, min_chars=int)
def line_spacing_consistent(doc, min_chars):
    paras = _long_body(doc, min_chars)
    main = _main_value(Counter(p.line_spacing for p in paras), "spacing")
    return _merge(doc, paras, lambda p: None if p.line_spacing == main else (f"The line spacing in this paragraph is {p.line_spacing}.", ""),
                  f"{main}, as in most body paragraphs", doc.structure_certain)


@check("paragraph_spacing_consistent", needs_original=True, min_chars=int)
def paragraph_spacing_consistent(doc, min_chars):
    paras = _long_body(doc, min_chars)

    def gap(p):
        return f"{p.space_before:g} pt before and {p.space_after:g} pt after"

    main = _main_value(Counter(map(gap, paras)), "spacing")
    return _merge(doc, paras, lambda p: None if gap(p) == main else (f"The space around this paragraph is {gap(p)}.", ""),
                  f"{main}, as in most body paragraphs", doc.structure_certain)


@check("margins_consistent", needs_original=True)
def margins_consistent(doc):
    portrait = [(i, s) for i, s in enumerate(doc.sections, 1) if not s.landscape]
    if not portrait:
        raise CouldntCheck("The Word file does not record its margins.")

    sides = ("left", "right", "top", "bottom")
    main = Counter(s.margins for _, s in portrait).most_common(1)[0][0]
    for i, s in portrait:
        if s.margins != main:
            odd = [(side, mine, usual) for side, mine, usual in zip(sides, s.margins, main) if mine != usual]
            start = next((p for p in doc.paragraphs[s.first_paragraph:] if p.text.strip()), None)
            yield Finding(f"The {', '.join(f'{side} margin is {mine:g} inches' for side, mine, _ in odd)} from this place on "
                          f"(Word section {i} of {len(doc.sections)}).",
                          ", ".join(f"{side} {usual:g} inches" for side, _, usual in odd) + ", as in most of the report", where(doc, start))
