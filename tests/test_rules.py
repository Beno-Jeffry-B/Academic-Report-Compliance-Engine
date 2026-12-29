"""Every defect must be reported by the right rule, at the right place, and by no other rule."""
import pytest
from defects import DEFECTS

from reportcheck.cli import run_check
from reportcheck.report import render_html, score
from reportcheck.rules import load_rulebook


def failed(run):
    return {r.rule["id"]: r for r in run.by_outcome("failed")}


def test_clean_report_has_no_findings_at_all(fixtures, every_rule):
    run = run_check(*fixtures(), every_rule, batch="2023-2028")
    assert [(f.rule_id, f.observed) for r in run.results for f in r.findings] == []
    assert [(r.rule["id"], r.reason) for r in run.by_outcome("couldnt_check")] == []
    assert score(run).percent == 100


@pytest.mark.parametrize("d", DEFECTS, ids=lambda d: d.name)
def test_defect(fixtures, every_rule, d):
    run = run_check(*fixtures(d.name, change=d.change, options=d.options, pdf_options=d.pdf_options, after_lists=d.after_lists), every_rule)
    bad = failed(run)
    assert d.rule in bad, f"not reported; other findings: {list(bad)}"
    result = bad[d.rule]
    assert (result.severity, len(result.findings)) == (d.severity, d.count), [f.observed for f in result.findings]
    if d.section:
        assert d.section in result.findings[0].location.section
    extra = {k: [f.observed for f in v.findings] for k, v in bad.items() if k != d.rule and k not in d.also}
    assert extra == {}


def test_every_rule_has_a_defect_fixture(every_rule):
    covered = {d.rule for d in DEFECTS}
    untested = {r["id"] for r in load_rulebook(every_rule).rules} - covered
    # These four are tested separately below or in test_reader.py
    assert untested == {"table.number-format", "equation.sequence", "pages.total"}


def test_table_number_format_equation_sequence_and_length(fixtures, every_rule):
    from defects import both, replace, shorten

    def change(items):
        both(replace("ct2", "Table 2.1", "Table 2"), replace("mt2", "Table 2.1", "Table 2"),
             replace("me", "(3.1)", "(3.4)"), *[shorten(c) for c in (2, 3, 4, 5)])(items)
        next(x for x in items if x.get("id") == "eq")["number"] = "3.4"

    bad = failed(run_check(*fixtures("three_warnings", change=change), every_rule))
    for rule in ("table.number-format", "equation.sequence", "pages.total"):
        assert bad[rule].severity == "warning"


def test_wrong_batch_is_an_error_when_the_right_one_is_given(fixtures):
    bad = failed(run_check(*fixtures(), batch="2022-2027"))
    assert bad["cover.batch"].severity == "error"


def test_word_file_alone_says_what_it_could_not_check(fixtures):
    run = run_check(fixtures()[0])
    skipped = {r.rule["id"]: r.reason for r in run.by_outcome("couldnt_check")}
    assert "contents.pages" in skipped and "PDF" in skipped["contents.pages"]
    assert run.errors == []
    assert "Could not be checked" in render_html(run)


def test_guessed_structure_never_produces_a_structural_error(fixtures):
    """Same defect, but headings are bold text instead of Heading styles."""
    from defects import remove

    run = run_check(*fixtures("no_styles", change=remove("open2", "end2"), options=dict(styles=False)))
    assert len(run.document.chapters) == 5
    result = failed(run)["chapter.opening"]
    assert result.severity == "warning" and result.findings[0].certainty == "inferred"
    assert run.errors == []


def test_wrong_pdf_is_noticed_and_page_rules_do_not_run(fixtures, tmp_path):
    from build_fixtures import clean_items, fill_lists
    from fake_pdf import lay_out, write_pdf

    other = clean_items(seed=99)
    pages = lay_out(other)
    fill_lists(other, pages.label)
    run = run_check(fixtures()[0], write_pdf(other, tmp_path / "other.pdf"))
    assert run.document.alignment.verdict == "mismatch"
    assert "contents.pages" in {r.rule["id"] for r in run.by_outcome("couldnt_check")}


def test_a_switched_off_rule_does_not_run_and_is_named(fixtures, every_rule):
    files = fixtures("nothing_cited", change=add_uncited)
    assert "references.match" in failed(run_check(*files, every_rule))
    run = run_check(*files)
    assert "references.match" not in {r.rule["id"] for r in run.results}
    assert "Switched off" in render_html(run) and score(run).percent == 100


def add_uncited(items):
    from defects import add_after

    add_after("r6", dict(t="ref", text="[7] B. Unused, \u201cA book nobody cites,\u201d Example Press, 2020."))(items)


def test_a_crashing_check_is_not_a_pass(fixtures, monkeypatch):
    from reportcheck.rules.base import REGISTRY

    def boom(doc, **_):
        raise ValueError("bug")

    monkeypatch.setattr(REGISTRY["table_borders"], "run", boom)
    run = run_check(fixtures()[0])
    assert next(r for r in run.results if r.rule["id"] == "table.borders").outcome == "couldnt_check"


def test_report_escapes_document_text(fixtures):
    from defects import replace

    run = run_check(fixtures("html_in_text", change=replace("p2.1", "This follows", "We <script>alert(1)</script> follow"))[0])
    page = render_html(run, "<b>name</b>")
    assert "<script>" not in page and "<b>name" not in page and "&lt;script&gt;" in page
