"""Works out chapters, headings, captions, equations, contents entries and scopes.

Headings are found by an evidence ladder; the rung used is recorded. Only the first two rungs are
Word's own markup and count as certain. Rules turn findings that rest on the others into warnings.
  1 heading style   2 outline level   3 contents bookmark   4 numbering   5 known title
"""
from __future__ import annotations

import re

from .model import Caption, Document, Equation, Heading, Paragraph, Table, TocEntry

FRONT = re.compile(r"^(acknowledge?ments?|synopsis|abstract|certificate|bona ?fide certificate|declaration|"
                   r"preface|list of (figures|tables|abbreviations|symbols|equations)[\w ,]*)$", re.I)
CONTENTS = re.compile(r"^(table of )?contents$", re.I)
REFERENCES = re.compile(r"^(references?|bibliography|works cited)$", re.I)
CONCLUSION = re.compile(r"^conclusions?\b", re.I)
APPENDIX = re.compile(r"^(appendix|appendices|annexure)\b", re.I)
CHAPTER = re.compile(r"^chapter\s*[-:]?\s*(\d+|[ivx]+)\b\s*[-–—:.]?\s*", re.I)
NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(?=\S)")
CAPTION = re.compile(r"^(figure|fig\.?|table|image|diagram|picture|screenshot|chart|graph|photo|illustration|plate)"
                     r"\s*[-:]?\s*(\d+(?:[.\-]\d+)*)\b\s*[-–—:.]*\s*(.*)$", re.I | re.S)
SENTENCE = re.compile(r"^(also |clearly |below |above )?(shows?|illustrates?|depicts?|gives?|presents?|lists?|describes?|is|are|was|"
                      r"represents?|summari[sz]es?|explains?|provides?|compares?|displays?|contains?|outlines?|and|"
                      r"demonstrates?|details?|highlights?|captures?|reports?|has|have|to|in|we|can|breaks?|traces?|maps?)\b", re.I)
EQ_NUMBER = re.compile(r"\(\s*(\d+(?:\.\d+)*)\s*\)\s*$")
TYPED_EQUATION = re.compile(r"^[^.!?]{1,90}=[^.!?]{1,90}?\s*\(\s*(\d+(?:\.\d+)*)\s*\)$")
MONO = re.compile(r"courier|consolas|cascadia|lucida console|menlo|monaco|source code|mono", re.I)
TYPED_BULLET = re.compile(r"^[•▪●◦‣∙○■➢➤✓\-–*]\s+\S")
TRAILING_PAGE = re.compile(r"^(.*?)[\s.…_]*?(?:\t|\s{2,}|\.{2,}|…)[\s.…_]*(\d{1,3}|[ivxl]{1,7})\s*$", re.I | re.S)
MIN_FIGURE_IN = 0.8  # smaller pictures are icons or logos


def _split(text: str, label: str) -> tuple[str, str, bool]:
    """-> (number, title, says 'chapter')"""
    text = re.sub(r"\s+", " ", f"{label} {text}" if label else text).strip()
    m = CHAPTER.match(text)
    if m:
        return m.group(1), text[m.end():].strip(), True
    m = NUMBER.match(text)
    if m:
        return m.group(1), text[m.end():].strip(), False
    return "", text, False


def _role(number, title, level, says_chapter):
    if CONTENTS.match(title):
        return "contents"
    if FRONT.match(title):
        return "front"
    if level > 1:
        return "section"
    for pattern, role in ((REFERENCES, "references"), (APPENDIX, "appendix"), (CONCLUSION, "conclusion")):
        if pattern.match(title):
            return role
    return "chapter"


def _heading(p: Paragraph) -> Heading | None:
    text = p.text.strip()
    if not text or p.in_table or p.in_textbox or p.in_toc_field or p.style.lower().startswith("toc"):
        return None
    if len(text) > 160 or p.math:
        return None
    number, title, chap = _split(p.text, p.label)
    known = any(r.match(title) for r in (CONTENTS, FRONT, REFERENCES)) or bool(
        re.match(r"^conclusions?( and future (work|scope|enhancements?))?$", title, re.I))
    level = p.outline_level
    if level and not p.in_toc_field and not CAPTION.match(text):
        evidence = "heading style" if p.style.lower().startswith("heading") else "outline level"
        if chap or (known and level <= 2):
            level = 1
        return Heading(p, level, number, title, evidence, _role(number, title, level, chap), chap)
    looks_like = (len(text) <= 100 and not text.endswith((".", ";", ",")) and "\t" not in text
                  and (_all_bold(p) or text.isupper()))
    if known and len(text) <= 60 and (looks_like or p.align == "center"):
        return Heading(p, 1, number, title, "known title", _role(number, title, 1, chap), chap)
    if chap and len(text) <= 100 and (looks_like or p.align == "center"):
        return Heading(p, 1, number, title, "numbering", _role(number, title, 1, chap), chap)
    if number and "." in number and looks_like:
        level = number.count(".") + 1
        return Heading(p, level, number, title, "numbering", "section", False)
    if p.toc_bookmark and looks_like:
        level = number.count(".") + 1 if number else 1
        return Heading(p, level, number, title, "contents bookmark", _role(number, title, level, chap), chap)
    return None


def _all_bold(p):
    runs = [r for r in p.runs if r.text.strip()]
    return bool(runs) and all(r.bold for r in runs)


def _find_headings(doc: Document):
    paras = [b for b in doc.blocks if isinstance(b, Paragraph)]
    contents_open = False
    prev: Heading | None = None
    blanks_since = 0
    for p in paras:
        if not p.text.strip():
            blanks_since += 1
            continue
        h = _heading(p)
        if h and contents_open and TRAILING_PAGE.match(p.text) and h.evidence not in ("heading style", "outline level"):
            h = None
        # "CHAPTER 2" on one line and its title on the next are one heading
        if prev and prev.says_chapter and not prev.title and blanks_since <= 3:
            if (h and not h.says_chapter and h.level <= 2 and "." not in h.number) or (
                    not h and len(p.text) <= 100 and (_all_bold(p) or p.text.isupper() or p.align == "center")
                    and not p.text.strip().endswith(".")):
                prev.title = (h.title if h else p.text.strip())
                prev.role = _role(prev.number, prev.title, 1, True)
                p.kind, p.heading = "heading", prev
                blanks_since = 0
                continue
        if h:
            p.kind, p.heading = "heading", h
            doc.headings.append(h)
            contents_open = h.role == "contents" or h.title.lower().startswith("list of")
            prev = h
        else:
            prev = None
        blanks_since = 0
    # Unnumbered top-level headings before the first real chapter (a cover title, say) are front matter.
    numbered = [h for h in doc.headings if h.role == "chapter" and h.number]
    if numbered:
        first = numbered[0].paragraph.index
        for h in doc.headings:
            if h.role in ("chapter", "section") and h.paragraph.index < first:
                h.role = "front"
    else:
        fronts = [h.paragraph.index for h in doc.headings if h.role in ("front", "contents")]
        for h in doc.headings:
            if h.role == "chapter" and fronts and h.paragraph.index < max(fronts):
                h.role = "front"
        # one lone top-level heading with nothing under it is a document title, not a chapter
        chapters = [h for h in doc.headings if h.role == "chapter"]
        if len(chapters) == 1:
            chapters[0].role = "front"


def _assign_scopes(doc: Document):
    scope, current = "cover", None
    of = {"front": "front_matter", "contents": "contents", "chapter": "chapters", "conclusion": "chapters",
          "references": "references", "appendix": "appendix"}
    for b in doc.blocks:
        if isinstance(b, Paragraph) and b.kind == "heading":
            current = b.heading
            # A front heading we don't know, such as "Academic Guide" on the certificate, stays part of the cover.
            if current.role != "front" or FRONT.match(current.title):
                scope = of.get(current.role, scope)
            if current.role == "front" and current.title.lower().startswith("list of"):
                scope = "contents"
        elif isinstance(b, Table) and scope in ("cover", "front_matter") and _is_contents_table(b):
            scope = "contents"  # the word CONTENTS is inside the table, so there is no heading to find
        b.scope, b.heading = scope, current
        for p in (b.paragraphs if isinstance(b, Table) else ()):
            p.scope, p.heading = scope, current


def _is_contents_table(t: Table):
    return any(CONTENTS.match(cell.strip()) for row in t.rows[:2] for cell in row)


def _continues(t: Table, before, converted) -> bool:
    """A table split over two pages can be two tables in the file, with the header row repeated.
    A converted file always splits them, with or without the header, so there the same columns are enough."""
    def header(x):
        return [c for c in x.rows[0] if c] if x.rows else []
    if not isinstance(before, Table) or not header(t):
        return False
    return header(t) == header(before) or converted and len(t.rows[0]) == len(before.rows[0])


def _figure_images(p):
    return [i for i in p.images if i.width_in >= MIN_FIGURE_IN and i.height_in >= MIN_FIGURE_IN]


def _classify(doc: Document):
    for p in doc.paragraphs:
        if p.kind == "heading":
            continue
        text = p.text.strip()
        mono = [r for r in p.runs if r.text.strip()]
        if p.is_display_math:
            p.kind = "equation"
        elif _figure_images(p) and len(text) < 160:
            p.kind = "figure"
        elif not text:
            p.kind = "empty"
        elif p.in_toc_field or re.match(r"(toc \d|table of figures)", p.style, re.I) or p.scope == "contents":
            p.kind = "toc"
        elif re.fullmatch(r"\(\s*\d+(\.\d+)+\s*\)", text):
            p.kind = "equation_number"
        elif mono and all(MONO.search(r.font or "") for r in mono) or "code" in p.style.lower():
            p.kind = "code"
        elif TYPED_EQUATION.match(text) and not p.in_table:
            p.kind = "equation"
        elif p.list_format or TYPED_BULLET.match(text) or p.style.lower().startswith("list bullet"):
            p.kind = "list"


def _is_caption(p: Paragraph, near_object: bool):
    if p.kind not in ("text", "list", "heading") or p.heading and p.heading.paragraph is p:
        return None
    m = CAPTION.match(p.text.strip())
    if not m or p.scope == "contents":
        return None
    styled = "caption" in p.style.lower()
    rest = m.group(3).strip()
    if styled:
        return m
    if len(p.text) > 200 or SENTENCE.match(rest):
        return None
    # A sentence can start "Figure 2.1, which ..."; a caption is short, or sits by its object, or is centred.
    return m if near_object and not rest.startswith(",") or p.align == "center" else None


def _objects_and_captions(doc: Document):
    blocks = [b for b in doc.blocks if not (isinstance(b, Paragraph) and b.kind == "empty")]

    def object_kind(b):
        if isinstance(b, Table):
            if any(p.images for p in b.paragraphs) and b.is_layout:
                return "figure"
            return None if b.is_layout else "table"
        return "figure" if b.kind == "figure" else None

    items = []  # (block, object kind or None, caption or None)
    for i, b in enumerate(blocks):
        kind, cap = object_kind(b), None
        if isinstance(b, Paragraph) and not (kind and not b.text.strip()):
            # A converter can put a picture inside a long paragraph, which is then text, not a figure.
            near = kind is not None or any(object_kind(x) or isinstance(x, Paragraph) and _figure_images(x)
                                           for x in blocks[max(0, i - 1):i] + blocks[i + 1:i + 2])
            m = _is_caption(b, near)
            if kind == "figure":  # picture and caption typed in one paragraph
                m = CAPTION.match(b.text.strip())
            if m:
                word = m.group(1).lower().rstrip(".")
                cap = Caption(b, m.group(1), {"figure": "figure", "fig": "figure", "table": "table"}.get(word, "other"),
                              m.group(2), re.sub(r"\s+", " ", m.group(3)).strip(), certain=not b.in_textbox)
                if kind == "figure":
                    cap.placement, cap.target = "below", "figure"
                else:
                    b.kind = "caption"
                doc.captions.append(cap)
        items.append((b, kind, cap))

    items = [x for i, x in enumerate(items)
             if not (x[1] == "table" and i and _continues(x[0], items[i - 1][0], doc.converted))]
    # Clusters: objects and captions with no other text between them.
    cluster = []
    for item in items + [(None, None, None)]:
        if item[1] or item[2]:
            cluster.append(item)
            continue
        for kind in ("figure", "table"):
            _pair(doc, cluster, kind)
        cluster = []

    for p in doc.paragraphs:  # captions typed inside text boxes (Word does this for floating pictures)
        if p.in_textbox and p.kind == "text":
            m = CAPTION.match(p.text.strip())
            if m:
                p.kind = "caption"
                word = m.group(1).lower().rstrip(".")
                doc.captions.append(Caption(p, m.group(1), {"figure": "figure", "fig": "figure", "table": "table"}
                                            .get(word, "other"), m.group(2), m.group(3).strip(), certain=False))
    doc.captions.sort(key=lambda c: c.paragraph.index)


def _pair(doc, cluster, kind):
    """Pairs captions with objects of one kind inside a cluster and records above/below.

    "tableA captionB tableB" can be read two ways, so both directions are tried. The one leaving
    fewer leftovers wins, and a tie goes to the correct layout (tables above, figures below).
    """
    objects = [b for b, k, c in cluster if k == kind and not c]
    caps = [c for _, k, c in cluster
            if c and not k and not c.placement and (c.kind == kind or c.kind == "other" and kind == "figure")]
    if not objects:
        # e.g. "Table 3.1" typed next to a picture: record what it really sits next to
        if len(cluster) == 2 and len(caps) == 1:
            other = next((k for _, k, _ in cluster if k), None)
            if other:
                caps[0].target = other
                caps[0].placement = "above" if cluster[0][2] is caps[0] else "below"
        return
    order = [b for b, k, c in cluster if k == kind and not c or c in caps]
    by_block = {id(c.paragraph): c for c in caps}

    def attempt(sequence):
        """Each caption claims what follows it: all consecutive pictures, but only one table."""
        pairs, claimed, open_cap = [], set(), None
        for b in sequence:
            if id(b) in by_block:
                open_cap = by_block[id(b)]
            elif open_cap is not None and (kind == "figure" or not any(c is open_cap for c, _ in pairs)):
                pairs.append((open_cap, b))
                claimed.add(id(b))
        paired = {id(c) for c, _ in pairs}
        leftovers = sum(id(o) not in claimed for o in objects) + sum(id(c) not in paired for c in caps)
        return leftovers, pairs, claimed

    tries = [("above", attempt(order)), ("below", attempt(order[::-1]))]
    if kind == "figure":
        tries.reverse()
    placement, (_, pairs, claimed) = min(tries, key=lambda t: t[1][0])
    for cap, _ in pairs:
        cap.placement, cap.target = placement, kind
    for b in objects:
        if id(b) not in claimed:
            (doc.uncaptioned_tables if isinstance(b, Table) else doc.uncaptioned_figures).append(b)


def _equations(doc: Document):
    flow = [p for p in doc.paragraphs if p.kind != "empty" and not p.in_textbox]
    for i, p in enumerate(flow):
        if p.kind != "equation":
            continue
        inside = re.search(r"#\s*\(?\s*(\d+(?:\.\d+)*)\s*\)?\s*$", p.math)
        m = EQ_NUMBER.search(p.text.strip())
        typed = not p.math
        if inside:
            eq = Equation(p, inside.group(1), True, True)
        elif m:
            tabbed = p.has_right_tab and "\t" in p.text or p.align == "right"
            eq = Equation(p, m.group(1), True, True if tabbed else None, certain=not typed)
        elif p.in_table:  # borderless one-row table: equation | number
            row = [q for q in doc.tables[p.table_index].paragraphs if q is not p]
            number = next((EQ_NUMBER.search(q.text) for q in row if EQ_NUMBER.search(q.text)), None)
            eq = Equation(p, number.group(1) if number else None, bool(number), True if number else None)
        else:
            nxt = flow[i + 1] if i + 1 < len(flow) else None
            below = nxt is not None and nxt.kind == "equation_number"
            eq = Equation(p, EQ_NUMBER.search(nxt.text).group(1) if below else None, False, None)
        doc.equations.append(eq)


def _toc(doc: Document):
    listing = "contents"
    for b in doc.blocks:
        if isinstance(b, Paragraph) and b.kind == "heading":
            t = b.text.lower()
            listing = "figures" if "figures" in t else "tables" if "list of tables" in t else "contents"
            continue
        if b.scope != "contents" and not (isinstance(b, Paragraph) and b.kind == "toc"):
            continue
        rows = ([(re.sub(r"\s+", " ", " ".join(r[:-1])), r[-1], b.paragraphs[0]) for r in b.rows if len(r) > 1]
                if isinstance(b, Table) else [])
        if isinstance(b, Paragraph) and b.text.strip():
            m = TRAILING_PAGE.match(f"{b.label} {b.text}".strip().replace("\n", " "))
            if m:
                rows = [(m.group(1), m.group(2), b)]
        for text, page, para in rows:
            if not re.fullmatch(r"\s*(\d{1,3}|[ivxl]{1,7})\s*", page, re.I):
                continue
            text = re.sub(r"[\s.…]+$", "", re.sub(r"\s+", " ", text)).strip()
            cap = CAPTION.match(text)
            number, title, _ = _split(text, "")
            if cap:
                number, title = cap.group(2), cap.group(3).strip()
            where = listing if not cap else ("tables" if cap.group(1).lower() == "table" else "figures")
            style_level = re.match(r"toc (\d)", para.style, re.I)
            level = max(number.count(".") + 1 if number else 1, int(style_level.group(1)) if style_level else 1)
            if title or number:
                doc.toc.append(TocEntry(title, number, page.strip(), level, where, para))


def work_out_structure(doc: Document) -> Document:
    _find_headings(doc)
    _assign_scopes(doc)
    _classify(doc)
    _objects_and_captions(doc)
    _equations(doc)
    _toc(doc)
    return doc
