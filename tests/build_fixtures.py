"""Builds a clean, realistic report and one-defect variants of it. No real student text anywhere.

    python tests/build_fixtures.py OUTDIR      writes every fixture as .docx (and .pdf)

A report is a list of plain items (see clean_items), so a defect is a small edit to that list.
PDFs come from tests/fake_pdf.py so the tests run without Word. test_word.py repeats the important
ones with PDFs exported by Word itself.
"""
from __future__ import annotations

import copy
import random
import struct
import sys
import zlib
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.enum.text import WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

SUBJECTS = ["The scheduling module", "The booking service", "The sensor gateway", "The storage layer", "The report builder",
            "The access policy", "The import job", "The search index", "The alert engine", "The cache"]
VERBS = ["reads", "groups", "validates", "forwards", "summarises", "records", "compares", "filters", "sorts", "replays"]
OBJECTS = ["hostel room requests", "library loan entries", "bus route timings", "laboratory slots", "canteen orders",
           "meter readings", "attendance rows", "event tickets", "parcel labels", "maintenance notes"]
ENDS = ["before the nightly run begins", "whenever a warden opens the dashboard", "so that late entries are not lost",
        "with a delay of under two seconds", "using the rules set by the office", "after each batch is confirmed",
        "while older records stay available", "in the order in which they arrived"]


def prose(rng, sentences=6) -> str:
    return " ".join(f"{rng.choice(SUBJECTS)} {rng.choice(VERBS)} {rng.choice(OBJECTS)} from block {rng.randint(1, 99)} "
                    f"{rng.choice(ENDS)}." for _ in range(sentences))


def png(width=600, height=300) -> bytes:
    rows = b"".join(b"\0" + b"".join(bytes((90, 130, (x // 40 + y // 40) % 2 * 120 + 90)) for x in range(width)) for y in range(height))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def clean_items(seed=7) -> list[dict]:
    rng = random.Random(seed)
    items = [dict(t="cover", text="HOSTEL RESOURCE PLANNER"), dict(t="cover", text="A PROJECT REPORT"),
             dict(t="cover", text="Submitted by"), dict(t="cover", text="A STUDENT (23AB01)"),
             dict(t="cover", text="BATCH 2023 - 2028"), dict(t="cover", text="NOVEMBER 2027"),
             dict(t="cover", text="EXAMPLE COLLEGE OF TECHNOLOGY"),
             dict(t="h1", text="ACKNOWLEDGEMENT", id="ack"),
             dict(t="p", text="I thank my guide and the department for their support. " + prose(rng, 4)),
             dict(t="h1", text="SYNOPSIS", id="syn"), dict(t="p", text=prose(rng, 8)), dict(t="p", text=prose(rng, 7)),
             dict(t="h1", text="CONTENTS", id="toc"), dict(t="toc"),
             dict(t="h1", text="LIST OF FIGURES", id="lof"), dict(t="lof"),
             dict(t="h1", text="LIST OF TABLES", id="lot"), dict(t="lot")]
    titles = ["INTRODUCTION", "SYSTEM ANALYSIS", "SYSTEM DESIGN", "IMPLEMENTATION", "TESTING"]
    for c, title in enumerate(titles, 1):
        items += [dict(t="h1", text=f"CHAPTER {c}\n{title}", id=f"ch{c}"),
                  dict(t="p", text=f"This chapter covers the work on {title.lower()}. " + prose(rng, 4), id=f"open{c}")]
        for s in range(1, 5):
            name = f"{rng.choice(['Handling', 'Tracking', 'Planning', 'Checking'])} {rng.choice(OBJECTS)} {c}{s}"
            items.append(dict(t="h2", text=f"{c}.{s} {name}", id=f"s{c}.{s}"))
            items.append(dict(t="p", text=prose(rng) + f" This follows the approach in [{(c + s) % 6 + 1}].", id=f"p{c}.{s}"))
            if s == 1:
                items += [dict(t="p", text=f"Figure {c}.1 shows how the parts are connected. " + prose(rng, 3), id=f"mf{c}"),
                          dict(t="fig", id=f"fig{c}"), dict(t="cap", text=f"Figure {c}.1 Overview of part {c}", id=f"cf{c}")]
            if s == 2:
                items += [dict(t="p", text=f"The main fields are listed in Table {c}.1. " + prose(rng, 3), id=f"mt{c}"),
                          dict(t="cap", text=f"Table {c}.1 Fields of part {c}", id=f"ct{c}"),
                          dict(t="table", id=f"tab{c}", rows=[["Field", "Meaning"], [f"code{c}", "Unique block code"],
                                                              [f"state{c}", "Current state"]])]
            if s == 3 and c == 3:
                items += [dict(t="p", text="The load on a block is given by equation (3.1). " + prose(rng, 3), id="me"),
                          dict(t="eq", math="L=r+q", number="3.1", id="eq")]
                items.append(dict(t="h3", text="3.3.1 Limits of the estimate"))
            items += [dict(t="p", text=prose(rng, 7), id=f"q{c}.{s}.{k}") for k in range(4)]
        items.append(dict(t="p", text="This chapter described the main decisions. " + prose(rng, 3), id=f"end{c}"))
    items += [dict(t="h1", text="CONCLUSION", id="conc"), dict(t="p", text=prose(rng, 7)), dict(t="p", text=prose(rng, 6)),
              dict(t="h1", text="REFERENCES", id="refs")]
    items += [dict(t="ref", text=f"[{n}] A. Writer, \u201cNotes on {OBJECTS[n]},\u201d Example Press, 201{n}.", id=f"r{n}")
              for n in range(1, 7)]
    return items


def find(items, id):
    return next(i for i, x in enumerate(items) if x.get("id") == id)


# -- writing the Word file -----------------------------------------------------------------------
def _field(p, instr, shown=""):
    for kind, text in (("begin", None), (None, instr), ("separate", None), ("text", shown), ("end", None)):
        r = p.add_run()
        if kind == "text":
            r.text = text
        elif kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            r._r.append(el)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
            r._r.append(el)


def write_docx(items, path, options=None):
    """options: styles=False (formatting by hand), font, page_field=False, word_toc=True (a real contents field)."""
    o = dict(styles=True, font="Arial", page_field=True, word_toc=False, front_format="lowerRoman", margins2=None)
    o.update(options or {})
    d = Document()
    normal = d.styles["Normal"]
    normal.font.name, normal.font.size = o["font"], Pt(12)
    normal.element.rPr.rFonts.set(qn("w:hAnsi"), o["font"])
    pf = normal.paragraph_format
    pf.line_spacing, pf.space_after, pf.space_before, pf.alignment = 1.5, Pt(6), Pt(0), AL.JUSTIFY
    for name, size, align in (("Heading 1", 16, AL.CENTER), ("Heading 2", 14, AL.LEFT), ("Heading 3", 12, AL.LEFT),
                              ("Caption", 11, AL.CENTER)):
        s = d.styles[name]
        fonts = s.element.get_or_add_rPr().find(qn("w:rFonts"))
        if fonts is not None:  # drop the theme font so the name below counts
            fonts.attrib.clear()
        s.font.name, s.font.size, s.font.bold, s.font.italic = o["font"], Pt(size), True, False
        s.font.color.rgb = RGBColor(0, 0, 0)
        s.paragraph_format.alignment, s.paragraph_format.space_after = align, Pt(8)
    toc_styles = {}
    for n in (1, 2, 3):
        s = d.styles.add_style(f"toc {n}", WD_STYLE_TYPE.PARAGRAPH)
        s.base_style = normal
        s.paragraph_format.tab_stops.add_tab_stop(Inches(6), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        s.paragraph_format.line_spacing, s.paragraph_format.alignment = 1.0, AL.LEFT
        toc_styles[n] = s
    section = d.sections[0]
    section.left_margin = section.right_margin = Inches(1.25)

    def number_footer(sec, fmt, start=None):
        sec.footer.is_linked_to_previous = False
        p = sec.footer.paragraphs[0]
        p.alignment = AL.CENTER
        if o["page_field"]:
            _field(p, " PAGE ", "1")
        num = OxmlElement("w:pgNumType")
        num.set(qn("w:fmt"), fmt)
        if start:
            num.set(qn("w:start"), str(start))
        sec._sectPr.append(num)

    seen_front = seen_body = False
    picture = Path(path).with_suffix(".png")
    picture.write_bytes(png())
    for it in items:
        t = it["t"]
        if t == "h1":
            body = it["id"].startswith("ch") and not seen_body
            if not seen_front or body:
                sec = d.add_section(WD_SECTION.NEW_PAGE)
                number_footer(sec, "decimal" if body else o["front_format"], 1)
                if body and o["margins2"]:
                    sec.left_margin = Inches(o["margins2"])
                seen_front, seen_body = True, seen_body or body
                new_page = False
            else:
                new_page = True
            p = d.add_paragraph(style="Heading 1" if o["styles"] else None)
            if new_page:
                p.paragraph_format.page_break_before = True
            if not o["styles"]:
                p.alignment = AL.CENTER
            for i, line in enumerate(it["text"].split("\n")):
                r = p.add_run(line)
                if i == 0 and "\n" in it["text"]:
                    r.add_break(WD_BREAK.LINE)
                if not o["styles"]:
                    r.bold, r.font.size = True, Pt(16)
        elif t in ("h2", "h3"):
            p = d.add_paragraph(style=("Heading 2" if t == "h2" else "Heading 3") if o["styles"] else None)
            r = p.add_run(it["text"])
            if not o["styles"]:
                r.bold, p.alignment = True, AL.LEFT
        elif t == "cover":
            p = d.add_paragraph(it["text"])
            p.alignment = AL.CENTER
        elif t in ("p", "ref"):
            p = d.add_paragraph(style=it.get("style"))
            for part in it.get("runs") or [dict(text=it["text"])]:
                r = p.add_run(part["text"])
                r.bold, r.italic = part.get("bold"), part.get("italic")
                if part.get("font"):
                    r.font.name = part["font"]
                if part.get("size"):
                    r.font.size = Pt(part["size"])
            if it.get("align") is not None:
                p.alignment = it["align"]
            if it.get("line"):
                p.paragraph_format.line_spacing = it["line"]
            if it.get("after") is not None:
                p.paragraph_format.space_after = Pt(it["after"])
        elif t == "cap":
            d.add_paragraph(it["text"], style="Caption")
        elif t == "fig":
            p = d.add_paragraph()
            p.alignment = AL.CENTER
            p.add_run().add_picture(str(picture), width=Inches(4))
        elif t == "table":
            tb = d.add_table(rows=0, cols=len(it["rows"][0]), style=it.get("style", "Table Grid"))
            for row in it["rows"]:
                for cell, text in zip(tb.add_row().cells, row):
                    cell.text = text
        elif t == "eq":
            p = d.add_paragraph()
            p.alignment = AL.LEFT
            m = "http://schemas.openxmlformats.org/officeDocument/2006/math"
            p._p.append(parse_xml(f'<m:oMath xmlns:m="{m}"><m:r><m:t>{it["math"]}</m:t></m:r></m:oMath>'))
            if it.get("number") and not it.get("next_line"):
                if not it.get("no_tab"):
                    p.paragraph_format.tab_stops.add_tab_stop(Inches(6), WD_TAB_ALIGNMENT.RIGHT)
                p.add_run(("  " if it.get("no_tab") else "\t") + f"({it['number']})")
            elif it.get("next_line"):
                d.add_paragraph(f"({it['number']})")
        elif t == "toc" and o["word_toc"]:
            _field(d.add_paragraph(), ' TOC \\o "1-2" \\h \\z \\u ', "Update this field")
        elif t in ("toc", "lof", "lot"):
            for level, text, page in it.get("entries", []):
                d.add_paragraph(f"{text}\t{page}", style=toc_styles[level])
    d.save(path)
    picture.unlink()
    return Path(path)


# -- page numbers in the contents ----------------------------------------------------------------
def fill_lists(items, label_of_item):
    """Sets the entries of the contents and lists. label_of_item: index of item -> printed page."""
    toc, lof, lot = [], [], []
    for i, it in enumerate(items):
        text = it.get("text", "").replace("\n", " ")
        if it["t"] == "h1" and it["id"] not in ("toc",):
            toc.append((1, text, label_of_item(i)))
        elif it["t"] == "h2":
            toc.append((2, text, label_of_item(i)))
        elif it["t"] == "cap" and text.startswith("Table"):
            lot.append((1, text, label_of_item(i)))
        elif it["t"] == "cap":
            lof.append((1, text, label_of_item(i)))
    for kind, entries in (("toc", toc), ("lof", lof), ("lot", lot)):
        for it in items:
            if it["t"] == kind:
                it.setdefault("entries", entries)


def build(outdir, name, change=None, options=None, pdf_options=None, after_lists=None):
    """Returns (docx, pdf). change(items) makes the defect; after_lists(items) edits the finished lists."""
    from fake_pdf import lay_out, write_pdf

    items = copy.deepcopy(clean_items())
    if change:
        change(items)
    pages = lay_out(items)
    fill_lists(items, lambda i: pages.label(i))
    if after_lists:
        after_lists(items)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    docx = write_docx(items, outdir / f"{name}.docx", options)
    return docx, write_pdf(items, outdir / f"{name}.pdf", **(pdf_options or {}))


if __name__ == "__main__":
    from defects import DEFECTS, demo_mistakes, entry

    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "fixtures" / "generated")
    build(out, "clean")
    build(out, "demo_mistakes", demo_mistakes, after_lists=entry("toc", "3.2 ", "2"))
    for d in DEFECTS:
        build(out, d.name, d.change, d.options, d.pdf_options, d.after_lists)
    print(f"{len(DEFECTS) + 2} reports written to {out}")
