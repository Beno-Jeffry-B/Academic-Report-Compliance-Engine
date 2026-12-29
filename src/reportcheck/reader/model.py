"""The normalised document. Every rule depends on this file and on nothing else in reader/."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Run:
    text: str
    font: str | None
    size: float | None  # points
    bold: bool
    italic: bool


@dataclass
class Image:
    width_in: float
    height_in: float
    floating: bool = False
    kind: str = "picture"  # picture | chart | shapes


@dataclass
class Paragraph:
    index: int
    text: str
    style: str = "Normal"
    runs: list[Run] = field(default_factory=list)
    align: str = "left"
    line_spacing: str = "1 line"
    space_before: float = 0.0
    space_after: float = 0.0
    label: str = ""  # automatic number Word prints but does not store as text, e.g. "1.1"
    list_format: str | None = None  # "bullet", "decimal", ... when Word numbers the paragraph
    outline_level: int | None = None  # 1-based, from a heading style or the paragraph itself
    has_right_tab: bool = False
    toc_bookmark: bool = False
    in_toc_field: bool = False
    page_break_before: bool = False
    in_table: bool = False
    in_textbox: bool = False
    images: list[Image] = field(default_factory=list)
    math: str = ""
    is_display_math: bool = False
    table_index: int | None = None
    # filled in by structure.py
    kind: str = "text"  # empty|heading|text|list|code|caption|figure|equation|toc|equation_number
    scope: str = "cover"  # cover|front_matter|contents|chapters|references|appendix
    heading: "Heading | None" = None  # nearest heading above (or itself)
    # filled in by aligner.py
    page: int | None = None  # 1-based physical PDF page where the paragraph starts
    end_page: int | None = None
    coverage: float = 0.0
    page_exact: bool = False

    @property
    def is_prose(self) -> bool:
        """A real paragraph, not a short line such as "Name: ..." or a hand-made heading."""
        text = self.text.strip()
        return self.kind == "text" and (len(text) >= 100 or len(text) >= 40 and text.endswith((".", "?", "!")))

    @property
    def visible_text(self) -> str:
        return f"{self.label} {self.text}".strip() if self.label else self.text.strip()


@dataclass
class Table:
    index: int
    paragraphs: list[Paragraph]
    rows: list[list[str]]
    missing_edges: int = 0
    total_edges: int = 0
    borders_certain: bool = True
    is_layout: bool = False  # used for positioning (equation + number, logo row), not data
    scope: str = "cover"
    heading: "Heading | None" = None

    @property
    def page(self):
        return next((p.page for p in self.paragraphs if p.page), None)


@dataclass
class Heading:
    paragraph: Paragraph
    level: int
    number: str  # "2", "2.1" or ""
    title: str
    evidence: str  # "heading style", "outline level", "contents bookmark", "numbering", "known title"
    role: str = "section"  # front|contents|chapter|conclusion|references|appendix|section
    says_chapter: bool = False  # the words "CHAPTER n" are printed

    @property
    def certain(self) -> bool:
        return self.evidence in ("heading style", "outline level")

    @property
    def display(self) -> str:
        return f"{self.number} {self.title}".strip()


@dataclass
class Caption:
    paragraph: Paragraph
    label: str  # as typed: Figure, Fig., Table, Image, ...
    kind: str  # figure | table | other
    number: str
    title: str
    placement: str | None = None  # above | below | None when no object is next to it
    target: str | None = None  # figure | table: what it sits next to
    certain: bool = True


@dataclass
class Equation:
    paragraph: Paragraph
    number: str | None
    same_line: bool
    right_aligned: bool | None  # None = cannot tell
    certain: bool = True


@dataclass
class TocEntry:
    title: str
    number: str
    page_label: str
    level: int
    listing: str  # contents | figures | tables
    paragraph: Paragraph | None = None


@dataclass
class Section:
    margins: tuple[float, float, float, float]  # left, right, top, bottom in inches
    landscape: bool
    number_format: str | None
    has_page_field: bool
    first_paragraph: int = 0  # index of the paragraph the section starts with


@dataclass
class PdfPage:
    number: int
    width: float
    height: float
    words: list[tuple]  # (x0, y0, x1, y1, text) without header/footer
    label: str | None  # printed page number, None when none was found


@dataclass
class Alignment:
    matched_share: float  # share of Word words found in the PDF, in order
    pdf_share: float  # share of PDF words found in the Word file
    located_share: float  # share of non-empty paragraphs given a page
    verdict: str  # match | partial | mismatch
    missing: int = 0  # full paragraphs of the Word file that are not in the PDF: a sign of an old export

    @property
    def trusted(self) -> bool:
        return self.verdict == "match" and not self.missing


@dataclass
class Document:
    blocks: list  # Paragraph | Table, in reading order
    paragraphs: list[Paragraph]  # all of them, including table cells and text boxes
    tables: list[Table]
    sections: list[Section]
    headings: list[Heading] = field(default_factory=list)
    captions: list[Caption] = field(default_factory=list)
    equations: list[Equation] = field(default_factory=list)
    toc: list[TocEntry] = field(default_factory=list)
    uncaptioned_figures: list[Paragraph] = field(default_factory=list)
    uncaptioned_tables: list[Table] = field(default_factory=list)
    pages: list[PdfPage] | None = None
    alignment: Alignment | None = None
    converted: bool = False  # made from a PDF by a converter, so spacing and margins are the converter's
    expected_batch: str | None = None  # typed in by the person running the check

    @property
    def chapters(self) -> list[Heading]:
        return [h for h in self.headings if h.role == "chapter"]

    @property
    def structure_certain(self) -> bool:
        """True when chapters came from Word's own heading markup, not from guessing."""
        tops = [h for h in self.headings if h.role in ("chapter", "conclusion", "references")]
        return bool(self.chapters) and all(h.certain for h in tops)

    def find_heading(self, role: str, *titles: str) -> Heading | None:
        for h in self.headings:
            if h.role == role and (not titles or any(t in h.title.lower() for t in titles)):
                return h
        return None

    def body_text(self) -> list[Paragraph]:
        """Prose paragraphs of the chapters. Without chapters: everything after the front matter."""
        scopes = ("chapters",) if self.chapters else ("chapters", "cover")
        return [p for p in self.blocks
                if isinstance(p, Paragraph) and p.scope in scopes and p.kind == "text"]

    def label_of(self, page: int | None) -> str | None:
        if not page or not self.pages:
            return None
        return self.pages[page - 1].label
