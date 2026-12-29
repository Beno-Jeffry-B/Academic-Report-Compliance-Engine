"""One entry per defect: how to make it, which rule must report it, and how."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from build_fixtures import find
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL


@dataclass
class Defect:
    name: str
    rule: str
    change: Callable | None = None
    severity: str = "error"
    count: int = 1
    section: str | None = None  # heading the finding must point at
    also: tuple = ()  # other rules that rightly react to the same defect
    options: dict | None = None
    pdf_options: dict | None = None
    after_lists: Callable | None = None


def edit(id, **values):
    return lambda items: items[find(items, id)].update(values)


def _runs(id, mark):
    def change(items):
        it = items[find(items, id)]
        words = it["text"].split()
        it["runs"] = [dict(text=" ".join(words[:5]) + " "), dict(text=" ".join(words[5:9]), **mark),
                      dict(text=" " + " ".join(words[9:]))]
    return change


def swap(a, b):
    def change(items):
        i, j = find(items, a), find(items, b)
        items[i], items[j] = items[j], items[i]
    return change


def remove(*ids):
    def change(items):
        for id in ids:
            del items[find(items, id)]
    return change


def replace(id, old, new):
    def change(items):
        it = items[find(items, id)]
        assert old in it["text"]
        it["text"] = it["text"].replace(old, new)
    return change


def both(*changes):
    return lambda items: [c(items) for c in changes]


def add_after(id, *new):
    def change(items):
        i = find(items, id) + 1
        items[i:i] = [dict(x) for x in new]
    return change


def shorten(chapter):
    def change(items):
        drop = (f"q{chapter}.", f"s{chapter}.3", f"p{chapter}.3", f"s{chapter}.4", f"p{chapter}.4")
        keep = [x for x in items if not str(x.get("id", "")).startswith(drop)]
        items[:] = keep
    return change


def entry(listing, match, page):
    def change(items):
        it = next(x for x in items if x["t"] == listing)
        it["entries"] = [(lv, t, page if match in t else p) for lv, t, p in it["entries"]]
    return change


def drop_entry(listing, match):
    def change(items):
        it = next(x for x in items if x["t"] == listing)
        it["entries"] = [e for e in it["entries"] if match not in e[1]]
    return change


def extra_entry(listing, *e):
    def change(items):
        next(x for x in items if x["t"] == listing)["entries"].insert(3, e)
    return change


LONG = "The office keeps a record of every request that is made in the term. " * 60
SECOND_TABLE = dict(t="table", rows=[["Name", "Use"], ["alpha", "first"], ["beta", "second"]])
BULLETS = [dict(t="p", text=t, style="List Bullet") for t in ("Quick entry of requests", "Clear daily summary", "Simple audit trail")]

DEFECTS = [
    # meeting notes, section 1
    Defect("font_family", "font.same-family", _runs("p2.1", dict(font="Georgia")), section="2.1"),
    Defect("font_not_arial", "font.arial", options=dict(font="Times New Roman"), severity="warning"),
    Defect("font_size", "font.same-size", _runs("p2.1", dict(size=15)), section="2.1"),
    Defect("not_justified", "text.justified", edit("p2.1", align=AL.LEFT), section="2.1"),
    Defect("line_spacing", "spacing.lines", edit("p2.1", line=1.0), section="2.1"),
    Defect("paragraph_spacing", "spacing.paragraphs", edit("p2.1", after=18), section="2.1"),
    Defect("margins", "spacing.margins", options=dict(margins2=1.75)),
    Defect("no_page_numbers", "pages.numbered", options=dict(page_field=False), pdf_options=dict(labels=lambda n, x: "")),
    Defect("page_number_jump", "pages.body-sequence", also=("contents.pages", "figure.list", "table.list"),
           pdf_options=dict(labels=lambda n, x: str(int(x) + 2) if x.isdigit() and int(x) > 20 else x)),
    Defect("contents_wrong_page", "contents.pages", after_lists=entry("toc", "3.2 ", "2"), section="3.2"),
    Defect("contents_missing_heading", "contents.headings", after_lists=drop_entry("toc", "4.2 "), section="4.2"),
    Defect("figure_list_wrong_page", "figure.list", after_lists=entry("lof", "Figure 2.1", "1")),
    Defect("table_list_missing", "table.list", after_lists=drop_entry("lot", "Table 4.1")),
    Defect("table_no_borders", "table.borders", edit("tab2", style="Normal Table"), section="2.2"),
    Defect("no_references", "references.last", remove("refs", *[f"r{n}" for n in range(1, 7)])),
    Defect("reference_not_cited", "references.match", severity="warning",
           change=add_after("r6", dict(t="ref", text="[7] B. Unused, \u201cA book nobody cites,\u201d Example Press, 2020."))),
    Defect("citation_not_listed", "references.match", replace("p2.1", " in [", " in [9] and ["), severity="warning"),
    Defect("equation_no_number", "equation.numbered", both(edit("eq", number=None), replace("me", "equation (3.1)", "the sum below"))),
    Defect("equation_number_next_line", "equation.numbered", edit("eq", next_line=True)),
    Defect("equation_number_not_right", "equation.right", edit("eq", no_tab=True)),
    Defect("equation_not_mentioned", "equation.mentioned", replace("me", "equation (3.1)", "a simple sum")),
    # meeting notes, section 2
    Defect("batch_vs_roll_number", "cover.batch", lambda items: [x.update(text="BATCH 2022 - 2027") for x in items
                                                                if x.get("text", "").startswith("BATCH")], severity="warning"),
    Defect("old_year_on_cover", "cover.same-date", lambda items: items.insert(2, dict(t="cover", text="NOVEMBER 2025"))),
    Defect("figure_not_mentioned", "figure.mentioned", replace("mf2", "Figure 2.1 shows", "The figure below shows"), section="2.1"),
    Defect("table_not_mentioned", "table.mentioned", replace("mt2", "Table 2.1", "the table below"), section="2.2"),
    Defect("called_image", "caption.called-figure", replace("cf2", "Figure", "Image"), section="2.1",
           also=("figure.list",)),
    Defect("figure_title_above", "caption.position", swap("fig2", "cf2"), section="2.1"),
    Defect("table_title_below", "caption.position", swap("tab2", "ct2"), section="2.2"),
    Defect("table_number_repeated", "table.sequence", add_after("p2.4", dict(t="cap", text="Table 2.1 Another list"), SECOND_TABLE),
           section="2.4"),
    Defect("table_number_skipped", "table.sequence", both(replace("mt2", "Table 2.1", "Table 2.3"), replace("ct2", "Table 2.1", "Table 2.3")),
           section="2.2"),
    Defect("figure_wrong_chapter", "figure.sequence", both(replace("mf2", "Figure 2.1", "Figure 6.1"), replace("cf2", "Figure 2.1", "Figure 6.1")),
           section="2.1"),
    Defect("figure_number_format", "figure.number-format", both(replace("mf2", "Figure 2.1", "Figure 2.1.4"),
                                                               replace("cf2", "Figure 2.1", "Figure 2.1.4")), section="2.1"),
    # the faculty review
    Defect("caption_missing", "caption.present", both(remove("cf2"), replace("mf2", "Figure 2.1", "The picture below")), section="2.1"),
    Defect("contents_too_deep", "contents.depth", after_lists=extra_entry("toc", 3, "3.3.1 Limits of the estimate", "19")),
    Defect("acknowledgement_two_pages", "pages.front-length", add_after("ack", dict(t="p", text=LONG)), section="ACKNOWLEDGEMENT"),
    Defect("front_pages_arabic", "pages.front-roman", options=dict(front_format="decimal"), count=2, also=("contents.pages",),
           pdf_options=dict(labels=lambda n, x: {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}.get(x, x))),
    Defect("chapter_too_short", "pages.chapter-length", shorten(5), section="TESTING"),
    Defect("chapter_opens_with_heading", "chapter.opening", remove("open2"), section="SYSTEM ANALYSIS"),
    Defect("chapter_ends_with_table", "chapter.ending", both(remove("end2"), add_after("q2.4.3", dict(t="p", text="Table 2.2 lists the rest of the names used here."),
                                                            dict(t="cap", text="Table 2.2 Names"), SECOND_TABLE)), section="2.4"),
    Defect("conclusion_numbered", "conclusion.unnumbered", edit("conc", text="CHAPTER 6\nCONCLUSION")),
    Defect("bullets", "text.no-bullets", add_after("p2.1", *BULLETS), severity="warning", section="2.1"),
    Defect("bold_in_paragraph", "text.no-emphasis", _runs("p2.1", dict(bold=True)), severity="warning", section="2.1"),
    Defect("italic_in_paragraph", "text.no-emphasis", _runs("p2.1", dict(italic=True)), severity="warning", section="2.1"),
    Defect("first_person", "text.no-first-person", replace("p2.1", "This follows", "We follow"), severity="warning", section="2.1"),
    # ours
    Defect("mention_of_missing_figure", "mention.exists", replace("mf2", "shows how", "and Figure 2.7 show how"), severity="warning"),
]

# One report with a dozen of the mistakes at once, for showing the tool to faculty.
demo_mistakes = both(
    swap("fig2", "cf2"), replace("mt3", "Table 3.1", "the table below"), edit("tab4", style="Normal Table"),
    replace("cf4", "Figure", "Image"), edit("eq", next_line=True), edit("conc", text="CHAPTER 6\nCONCLUSION"),
    replace("p2.1", "This follows", "We follow"), edit("p5.1", align=AL.LEFT), add_after("p2.1", *BULLETS), remove("open5"),
    add_after("p4.4", dict(t="cap", text="Table 4.1 Another list"), SECOND_TABLE))
