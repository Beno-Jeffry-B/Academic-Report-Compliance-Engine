"""The riskiest part: is each Word paragraph put on the right PDF page?

These use the built-in page layout, whose true pages are known. test_word.py and
tools/measure_alignment.py ask Microsoft Word for the truth instead.
"""
import random

import pytest
from build_fixtures import build, clean_items, fill_lists, write_docx
from fake_pdf import lay_out, write_pdf

from reportcheck.reader import read_report
from reportcheck.reader.aligner import match_words, words_of


def edited_pair(tmp_path, share, seed=1):
    """A PDF, and a Word file in which this share of the body sentences was rewritten afterwards."""
    items = clean_items()
    pages = lay_out(items)
    fill_lists(items, pages.label)
    pdf = write_pdf(items, tmp_path / "old.pdf")
    truth = {it["text"]: pages.start[i] + 1 for i, it in enumerate(items) if it["t"] in ("h1", "h2")}
    rng = random.Random(seed)
    for it in items:
        if it["t"] == "p":
            it["text"] = ". ".join(" ".join(rng.choice(["amber", "basil", "cedar", "dune", "ember", "fjord", "grove"]) for _ in s.split())
                                   if rng.random() < share else s for s in it["text"].split(". "))
    doc = read_report(write_docx(items, tmp_path / "new.docx"), pdf)
    return doc, truth


def test_every_heading_and_paragraph_is_on_the_right_page(tmp_path):
    items = clean_items()
    pages = lay_out(items)
    fill_lists(items, pages.label)
    doc = read_report(write_docx(items, tmp_path / "a.docx"), write_pdf(items, tmp_path / "a.pdf"))
    truth = [pages.start[i] + 1 for i, it in enumerate(items) if it["t"] in ("p", "h1", "h2", "h3", "cap", "ref")]
    ours = [p.page for p in doc.paragraphs if p.text.strip() and not p.in_table and p.kind not in ("toc", "equation") and p.scope != "cover"]
    assert ours == truth
    assert (doc.alignment.verdict, doc.alignment.missing) == ("match", 0)


@pytest.mark.parametrize("share, verdict", [(0.0, "match"), (0.03, "match"), (0.10, "partial"), (0.40, "mismatch")])
def test_edits_after_export(tmp_path, share, verdict):
    doc, truth = edited_pair(tmp_path, share)
    assert doc.alignment.verdict == verdict
    if verdict == "mismatch":
        assert all(p.page is None for p in doc.paragraphs)
        return
    found = {h.paragraph.text: h.paragraph.page for h in doc.headings if h.paragraph.page_exact}
    wrong = {t: (p, truth[t]) for t, p in found.items() if t in truth and p != truth[t]}
    assert wrong == {}
    assert len(found) >= 0.97 * len(truth)


def test_one_rewritten_paragraph_makes_page_findings_warnings(tmp_path):
    from reportcheck.rules import load_rulebook, run_rulebook

    items = clean_items()
    pages = lay_out(items)
    fill_lists(items, lambda i: "3")  # wrong page numbers in every list
    pdf = write_pdf(items, tmp_path / "old.pdf")
    next(x for x in items if x.get("id") == "p2.1")["text"] = "Something completely different now stands here. " * 6
    doc = read_report(write_docx(items, tmp_path / "new.docx"), pdf)
    assert (doc.alignment.verdict, doc.alignment.missing, doc.alignment.trusted) == ("match", 1, False)
    run = run_rulebook(doc, load_rulebook())
    pages_rule = next(r for r in run.results if r.rule["id"] == "contents.pages")
    assert pages_rule.findings and pages_rule.severity == "warning"


def test_words_survive_ligatures_case_and_hyphens():
    assert words_of("The \ufb01rst Work\u00adflow, state-of-the-art") == ["the", "first", "workflow", "state", "of", "the", "art"]


def test_repeated_text_is_matched_in_order():
    a = "contents one two three body one two three end of the story here".split()
    m = match_words(a, a)
    assert m == {i: i for i in range(len(a))}
