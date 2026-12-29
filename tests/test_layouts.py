"""A correct report built from the awkward layouts students really use. Nothing may be reported.

Automatic heading numbers, front titles typed in bold, contents typed into a table, a cover logo,
two pictures under one caption, a picture framed by a table, "Fig" for "Figure", code, "[0, 1]",
"Phase I", and a bibliography numbered by Word.
"""
import random

from build_fixtures import _field, png, prose
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from reportcheck.cli import run_check

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make(folder):
    rng, picture = random.Random(3), folder / "i.png"
    picture.write_bytes(png())
    d = Document()
    normal = d.styles["Normal"]
    normal.font.name, normal.font.size, normal.paragraph_format.line_spacing = "Arial", Pt(12), 1.5
    for name in ("Heading 1", "Heading 2"):
        fonts = d.styles[name].element.get_or_add_rPr().find(qn("w:rFonts"))
        if fonts is not None:
            fonts.attrib.clear()
        d.styles[name].font.name = "Arial"

    numbering = d.part.numbering_part.element
    levels = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="{t}"/></w:lvl>'
                     for i, t in enumerate(("CHAPTER %1", "%1.%2")))
    numbering.insert(0, parse_xml(f'<w:abstractNum {W} w:abstractNumId="77">{levels}</w:abstractNum>'))
    numbering.append(parse_xml(f'<w:num {W} w:numId="77"><w:abstractNumId w:val="77"/></w:num>'))

    def numbered(element, level, num=77):
        element.get_or_add_pPr().append(parse_xml(f'<w:numPr {W}><w:ilvl w:val="{level}"/><w:numId w:val="{num}"/></w:numPr>'))

    for level, name in enumerate(("Heading 1", "Heading 2")):
        numbered(d.styles[name].element, level)

    def para(text, align=AL.JUSTIFY):
        d.add_paragraph(text).alignment = align

    def front_title(text):
        p = d.add_paragraph()
        p.alignment, p.paragraph_format.page_break_before = AL.CENTER, True
        p.add_run(text).bold = True

    for text in ("HOSTEL PLANNER", "23AB01 A STUDENT", "2023-2028 BATCH"):
        para(text, AL.CENTER)
    d.add_picture(str(picture), width=Inches(1.7))
    para("This is to certify that the report is a record of the work done by the student in the academic year 2026-2027.")
    front_title("ACKNOWLEDGEMENT")
    para("I am grateful to my guide. " + prose(rng, 4))
    front_title("TABLE OF CONTENTS")
    contents = d.add_table(rows=0, cols=3, style="Table Grid")
    front_title("SYNOPSIS")
    para(prose(rng))
    listed = []
    for c, title in enumerate(("INTRODUCTION", "SYSTEM DESIGN", "RESULTS"), 1):
        d.add_heading(title, 1)
        listed.append((str(c), title))
        para("This chapter explains the topic. " + prose(rng, 5))
        for s in (1, 2):
            name = f"Part {c}{s} of the plan"
            d.add_heading(name, 2)
            listed.append((f"{c}.{s}", name))
            para(prose(rng, 7))
            if s == 1:
                para(f"Fig {c}.1 and Fig {c}.2 show two views. The dimensions follow [{c}].")
                d.add_picture(str(picture), width=Inches(2))
                d.add_picture(str(picture), width=Inches(2))
                para(f"Fig {c}.1: Two views of the block", AL.CENTER)
                frame = d.add_table(1, 1)
                frame.cell(0, 0).paragraphs[0].add_run().add_picture(str(picture), width=Inches(3))
                para(f"Fig {c}.2: Block in a frame", AL.CENTER)
            else:
                para(f"As Table {c}.1 shows, rules differ. The value lies in [0, 1] and array[2] holds it.")
                para(f"Table {c}.1: Rules", AL.CENTER)
                table = d.add_table(3, 2, style="Table Grid")
                for row in table.rows:
                    for cell in row.cells:
                        cell.text = "value x"
                para("The function below reads the block.")
                for line in ("def read(block):", "    return store[block]"):
                    r = d.add_paragraph().add_run(line)
                    r.font.name, r.font.size = "Courier New", Pt(10)
        para("In short, the Phase I plan was met. " + prose(rng, 3))
    for title in ("CONCLUSION", "BIBLIOGRAPHY"):
        numbered(d.add_heading(title, 1)._p, 0, num=0)
        listed.append(("", title))
        if title == "CONCLUSION":
            para(prose(rng))
    for n in (1, 2, 3):
        d.add_paragraph(f"A. Writer, Notes {n}, https://example.org/{n}", style="List Number")
    for number, title in listed:
        for cell, text in zip(contents.add_row().cells, (number, title, "1")):
            cell.text = text
    _field(d.sections[0].footer.paragraphs[0], " PAGE ", "1")
    d.save(folder / "messy.docx")
    return folder / "messy.docx"


def test_awkward_but_correct_layouts_are_left_alone(tmp_path):
    run = run_check(make(tmp_path))
    assert [(f.rule_id, f.observed) for r in run.results for f in r.findings] == []
    doc = run.document
    assert [(h.number, h.title) for h in doc.chapters] == [("1", "INTRODUCTION"), ("2", "SYSTEM DESIGN"), ("3", "RESULTS")]
    assert (len(doc.captions), len(doc.toc)) == (9, 11)
