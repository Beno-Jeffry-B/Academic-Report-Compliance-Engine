import pytest
from build_fixtures import build, clean_items, write_docx
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.shared import Inches

from reportcheck.reader import ReaderError, read_report
from reportcheck.reader.docx_parser import parse_docx
from reportcheck.rules import RulebookError, load_rulebook, run_rulebook
from reportcheck.rules.checks.captions import mentions
from reportcheck.rules.checks.chapters import PRONOUN
from reportcheck.rules.checks.references import CITATION
from reportcheck.rules.loader import DEFAULT_RULEBOOK


def save(tmp_path, build_it):
    d = Document()
    build_it(d)
    d.save(tmp_path / "t.docx")
    return read_report(tmp_path / "t.docx")


def rule(doc, id):
    return next(r for r in run_rulebook(doc, load_rulebook()).results if r.rule["id"] == id)


# -- structure --------------------------------------------------------------------------------
def test_chapter_number_and_title_on_two_lines(tmp_path):
    def make(d):
        for n, title in ((1, "INTRODUCTION"), (2, "DESIGN")):
            d.add_paragraph(f"CHAPTER {n}", style="Heading 1")
            d.add_paragraph(title, style="Heading 1")
            d.add_paragraph("Some text that opens the chapter and says what it is about in one line.")
    doc = save(tmp_path, make)
    assert [(h.number, h.title) for h in doc.chapters] == [("1", "INTRODUCTION"), ("2", "DESIGN")]
    assert rule(doc, "chapter.opening").outcome == "passed"


def test_hand_made_headings_are_found_but_not_certain(tmp_path):
    docx = write_docx(clean_items(), tmp_path / "x.docx", dict(styles=False))
    doc = read_report(docx)
    assert len(doc.chapters) == 5 and not doc.structure_certain
    assert {h.evidence for h in doc.chapters} == {"numbering"}
    assert len([h for h in doc.headings if h.level == 2]) == 20


def test_heading_style_is_certain(fixtures):
    doc = read_report(fixtures()[0])
    assert doc.structure_certain and {h.evidence for h in doc.chapters} == {"heading style"}


def test_font_comes_from_theme_through_the_style_chain(tmp_path):
    d = Document()
    d.add_paragraph("Text in the heading font", style="Heading 2")
    d.save(tmp_path / "t.docx")
    run = parse_docx(tmp_path / "t.docx").paragraphs[0].runs[0]
    assert run.font == "Calibri" and run.bold  # major theme font of python-docx's template


# -- captions ---------------------------------------------------------------------------------
def test_sentence_starting_with_figure_is_not_a_caption(tmp_path):
    from build_fixtures import png
    (tmp_path / "p.png").write_bytes(png())

    def make(d):
        d.add_heading("CHAPTER 1 INTRODUCTION", 1)
        d.add_paragraph("Figure 1.1 shows the flow of a request through the system.")
        d.add_picture(str(tmp_path / "p.png"), width=Inches(3))
        d.add_paragraph("Figure 1.1 Flow of a request")
    doc = save(tmp_path, make)
    assert [(c.title, c.placement) for c in doc.captions] == [("Flow of a request", "below")]


def test_uncaptioned_table_followed_by_captioned_one(tmp_path):
    def make(d):
        d.add_heading("CHAPTER 1 INTRODUCTION", 1)
        d.add_table(2, 2, style="Table Grid")
        d.add_paragraph("Table 1.1 Modules", style="Caption")
        d.add_table(2, 2, style="Table Grid")
    doc = save(tmp_path, make)
    assert doc.captions[0].placement == "above" and len(doc.uncaptioned_tables) == 1


def test_ranges_of_figures_count_as_mentions(tmp_path):
    doc = save(tmp_path, lambda d: d.add_paragraph("See Figures 2.1 to 2.4, Table 3.1 and Table 3.2, and Fig. 4.1."))
    assert set(mentions(doc)) == {("figure", x) for x in ("2.1", "2.2", "2.3", "2.4", "4.1")} | {("table", "3.1"), ("table", "3.2")}


def test_partly_drawn_table_is_only_a_warning(tmp_path):
    doc = save(tmp_path, lambda d: d.add_table(2, 2, style="Light List"))
    assert rule(doc, "table.borders").severity == "warning"


# -- text rules -------------------------------------------------------------------------------
@pytest.mark.parametrize("text, hit", [("we built it", True), ("Then I tested it", True), ("Our design works", True), ("I've seen", True),
                                       ("Phase I began", False), ("disk I/O is slow", False), ("the west wing", False),
                                       ("Schedule I items", False), ("an hourly job", False), ("Type I error", False)])
def test_first_person(text, hit):
    assert bool(PRONOUN.search(text)) is hit


@pytest.mark.parametrize("text, hits", [("as in [3]", 1), ("as in [1, 4-6]", 1), ("items[2] is", 0), ("the year [2020]", 0)])
def test_citation_pattern(text, hits):
    assert len(CITATION.findall(text)) == hits


# -- bad input --------------------------------------------------------------------------------
def test_unreadable_files_give_a_clear_message(tmp_path, fixtures):
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ReaderError, match="readable .docx"):
        read_report(bad)
    with pytest.raises(ReaderError, match="PDF"):
        read_report(fixtures()[0], bad)


@pytest.mark.parametrize("old, new, message", [
    ("check: table_borders", "check: tabel_borders", "unknown check"),
    ("params: {min_pages: 3}", "params: {min_page: 3}", "unknown parameter"),
    ("params: {min_pages: 3}", "params: {min_pages: three}", "wrong type"),
    ("id: table.borders", "id: table.sequence", "used twice"),
    ("severity: error", "severity: fatal", "fatal"),
])
def test_rulebook_mistakes_stop_the_run(tmp_path, old, new, message):
    text = DEFAULT_RULEBOOK.read_text(encoding="utf-8")
    assert old in text
    (tmp_path / "r.yaml").write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(RulebookError, match=message):
        load_rulebook(tmp_path / "r.yaml")


def test_changing_a_value_needs_no_code(tmp_path, fixtures):
    text = DEFAULT_RULEBOOK.read_text(encoding="utf-8").replace("params: {min_pages: 3}", "params: {min_pages: 30}")
    (tmp_path / "r.yaml").write_text(text, encoding="utf-8")
    run = run_rulebook(read_report(*fixtures()), load_rulebook(tmp_path / "r.yaml"))
    assert len(next(r for r in run.results if r.rule["id"] == "pages.chapter-length").findings) == 5
