"""What a third real report taught us. Its Word file had been made from the PDF by a converter.
Rebuilt with generated text only."""
import zipfile

import pytest
from build_fixtures import SUBJECTS, clean_items
from defects import add_after, edit
from docx import Document
from docx.shared import Inches

from reportcheck.cli import run_check
from reportcheck.report import render_html
from reportcheck.rules.checks.references import AUTHOR_YEAR

CUSTOM = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
          'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
          '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Converter"><vt:lpwstr>Some converter</vt:lpwstr>'
          '</property></Properties>')


def rule(run, id):
    return next(r for r in run.results if r.rule["id"] == id)


def test_page_numbers_are_read_when_the_first_page_has_a_tiny_margin(fixtures, tmp_path):
    docx, pdf = fixtures()
    d = Document(docx)
    d.sections[0].bottom_margin = Inches(0.2)
    d.save(tmp_path / "tiny.docx")
    run = run_check(tmp_path / "tiny.docx", pdf)
    assert [p.label for p in run.document.pages][-1].isdigit()
    assert rule(run, "contents.pages").outcome == "passed"


def test_contents_typed_in_a_table_are_read(fixtures, tmp_path):
    docx, pdf = fixtures()
    d = Document(docx)
    heading = next(p for p in d.paragraphs if p.text == "CONTENTS")
    lines = []
    for el in heading._p.itersiblings():
        text = "".join(t.text or "" if t.tag.endswith("}t") else "\t" for t in el.iter() if t.tag.endswith(("}t", "}tab")) and
                       not t.getparent().tag.endswith("}tabs"))
        if text == "LIST OF FIGURES":
            break
        lines.append((el, text))
    table = d.add_table(rows=0, cols=2)
    for left, right in [("CONTENTS", ""), ("CHAPTERS", "PAGE NO.")] + [t.split("\t") for _, t in lines]:
        for cell, text in zip(table.add_row().cells, (left, right)):
            cell.text = text
    heading._p.addprevious(table._tbl)
    for el in [heading._p] + [el for el, _ in lines]:
        el.getparent().remove(el)
    d.save(tmp_path / "table.docx")
    run = run_check(tmp_path / "table.docx", pdf)
    assert len([e for e in run.document.toc if e.listing == "contents"]) == len(lines) == 31
    assert rule(run, "contents.headings").outcome == rule(run, "contents.pages").outcome == "passed"


@pytest.mark.parametrize("text, hit", [("After (October 2026)", False), ("in (Sept. 2025)", False), ("(May 2026)", False),
                                       ("as shown (Mayer 2019)", True), ("as shown (Rao et al., 2021)", True)])
def test_a_date_in_brackets_is_not_a_citation(text, hit):
    assert bool(AUTHOR_YEAR.search(text)) is hit


def test_a_table_split_over_two_pages_counts_once(fixtures):
    header = ["Field", "Meaning"]
    split = add_after("p2.4", dict(t="table", rows=[header, ["a", "1"]]), dict(t="p", text=" "), dict(t="table", rows=[header, ["b", "2"]]))
    assert len(rule(run_check(fixtures("split_table", change=split)[0]), "caption.present").findings) == 1


def test_spacing_of_a_converted_file_is_not_judged(fixtures, tmp_path):
    from docx.enum.text import WD_ALIGN_PARAGRAPH as AL

    docx, _ = fixtures("left_in_converted", change=edit("p2.1", align=AL.LEFT))
    assert rule(run_check(docx), "text.justified").outcome == "failed"
    made = tmp_path / "converted.docx"
    made.write_bytes(docx.read_bytes())
    with zipfile.ZipFile(made, "a") as z:
        z.writestr("docProps/custom.xml", CUSTOM)
    run = run_check(made)
    for id in ("text.justified", "spacing.lines", "spacing.paragraphs", "spacing.margins", "table.borders"):
        assert rule(run, id).outcome == "couldnt_check"
    assert "made by converting a PDF" in render_html(run)


def test_one_front_page_date_older_than_the_work_is_a_warning(fixtures):
    def change(items):
        items[next(i for i, x in enumerate(items) if x.get("id") == "p2.1")]["text"] += " The trial ended in March 2028."

    (f,) = rule(run_check(fixtures("old_date", change=change)[0]), "cover.same-date").findings
    assert f.severity == "warning" and "March 2028" in f.observed


def test_the_words_at_fault_are_highlighted(fixtures):
    first = next(x for x in clean_items() if x.get("id") == "p2.1")["text"]
    assert any(first.startswith(s) for s in SUBJECTS)
    start, end = first[:200], first[200:]
    change = lambda items: items[next(i for i, x in enumerate(items) if x.get("id") == "p2.1")].update(  # noqa: E731
        runs=[dict(text=start), dict(text="Odd words here ", font="Georgia"), dict(text=end)])
    run = run_check(fixtures("odd_words", change=change)[0])
    (f,) = rule(run, "font.same-family").findings
    assert f.observed == "Some words here are in Georgia."
    assert "<mark>Odd words here</mark>" in render_html(run)


# A fourth report: the corrected version of the third, converted again.
def paragraph(items, id):
    return next(i for i, x in enumerate(items) if x.get("id") == id)


def test_a_reference_cut_in_two_by_the_converter_still_counts(fixtures):
    def change(items):
        i = paragraph(items, "mf2")
        items[i:i + 1] = [dict(t="p", runs=[dict(text="The parts are connected as shown in "), dict(text="Figure", bold=True)]),
                          dict(t="p", runs=[dict(text="2.1 ,", bold=True), dict(text=" which gives the whole picture of the module.")])]

    assert run_check(*fixtures("cut_reference", change=change)).by_outcome("failed") == []


def test_neighbouring_table_cells_are_not_a_cut_reference(fixtures):
    change = edit("tab2", rows=[["Data", "Count"], ["Rows without figures", "1,250"]])
    assert rule(run_check(fixtures("cells", change=change)[0]), "mention.exists").outcome == "passed"


@pytest.mark.parametrize("mark", ["bold", "italic"])
@pytest.mark.parametrize("words", ["Figure 2.1", "Figures 2.1, 3.1 and 4.1", "Table 2.1."])
def test_references_may_be_bold_or_italic(fixtures, mark, words):
    def change(items):
        items[paragraph(items, "p2.1")].update(runs=[dict(text="The parts described earlier are shown again in "),
                                                     {"text": words, mark: True}, dict(text=" for the reader to compare them.")])

    name = f"{mark}_{words}".replace(" ", "_").replace(".", "_").replace(",", "")
    result = rule(run_check(fixtures(name, change=change)[0]), "text.no-emphasis")
    assert result.outcome == "passed"


def test_other_bold_words_beside_a_reference_are_still_found(fixtures):
    def change(items):
        items[paragraph(items, "p2.1")].update(runs=[dict(text="The parts described earlier are shown again in "),
                                                     dict(text="Figure 2.1 very clearly", bold=True), dict(text=" for the reader.")])

    (f,) = rule(run_check(fixtures("bold_beside", change=change)[0]), "text.no-emphasis").findings
    assert f.mark == "very clearly"


def test_a_converted_table_split_without_its_header_counts_once(fixtures, tmp_path):
    change = add_after("tab2", dict(t="p", text=" "), dict(t="table", rows=[["more", "rows"], ["of", "it"]]))
    docx, _ = fixtures("headerless_split", change=change)
    assert len(rule(run_check(docx), "caption.present").findings) == 1  # in a normal file it is a second table
    made = tmp_path / "converted.docx"
    made.write_bytes(docx.read_bytes())
    with zipfile.ZipFile(made, "a") as z:
        z.writestr("docProps/custom.xml", CUSTOM)
    assert rule(run_check(made), "caption.present").outcome == "passed"


def test_a_caption_after_a_picture_inside_a_long_paragraph_is_read(fixtures, tmp_path):
    docx, _ = fixtures()
    d = Document(docx)
    caption = next(p for p in d.paragraphs if p.text.startswith("Figure 2.1 Overview") and p.style.name == "Caption")
    before = next(p for p in d.paragraphs if p.text.startswith("Figure 2.1 shows"))
    picture = caption._p.getprevious()
    before._p.append(picture.find(".//{*}drawing").getparent())
    picture.getparent().remove(picture)
    caption.style = d.styles["Normal"]
    d.save(tmp_path / "inside.docx")
    run = run_check(tmp_path / "inside.docx")
    assert "2.1" in [c.number for c in run.document.captions if c.kind == "figure"]
    assert rule(run, "mention.exists").outcome == "passed"


def test_the_certificate_page_is_part_of_the_cover(fixtures, tmp_path):
    docx, _ = fixtures()
    d = Document(docx)
    ack = next(p for p in d.paragraphs if p.text == "ACKNOWLEDGEMENT")
    ack.insert_paragraph_before("Academic Guide", style="Heading 2")
    ack.insert_paragraph_before().add_run("12.11.2027").font.name = "Georgia"
    d.save(tmp_path / "certificate.docx")
    assert rule(run_check(tmp_path / "certificate.docx"), "font.same-family").outcome == "passed"
