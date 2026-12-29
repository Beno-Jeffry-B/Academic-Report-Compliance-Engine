"""What two real, reviewed reports taught us, rebuilt with generated text only."""
from build_fixtures import clean_items
from defects import add_after, both, remove, replace
from fake_pdf import lay_out

from reportcheck.cli import run_check
from reportcheck.reader import read_report
from reportcheck.report import render_html
from reportcheck.rules import load_rulebook, run_rulebook

LAST = len(lay_out(clean_items()).pages) - 1  # the References page


def rule(run, id):
    return next(r for r in run.results if r.rule["id"] == id)


def shift(listing, count):
    """The last `count` lines of a list are one page behind, as when text was added and the list was not updated."""
    def change(items):
        it = next(x for x in items if x["t"] == listing)
        entries = it["entries"]
        n = len(entries) - count
        it["entries"] = entries[:n] + [(lv, t, str(int(p) - 1) if p.isdigit() else p) for lv, t, p in entries[n:]]
    return change


def relabel(text, page):
    def change(items):
        it = next(x for x in items if x["t"] == "toc")
        it["entries"] = [(lv, t, page if t == text else p) for lv, t, p in it["entries"]]
    return change


def test_contents_never_updated_is_one_finding_with_every_line_listed(fixtures):
    run = run_check(*fixtures("stale_contents", after_lists=shift("toc", 12)))
    (f,) = rule(run, "contents.pages").findings
    assert f.severity == "error" and f.observed.startswith("12 of 31 contents lines show the wrong page, for example: ")
    assert f.expected == "The right number on each of these"
    assert len(f.details) == 12 and f.observed.count("is listed on page") == 3
    assert f.location.page  # still points at the first wrong line
    assert "Show all 12" in render_html(run)
    assert [r.rule["id"] for r in run.by_outcome("failed")] == ["contents.pages"]


def test_a_few_wrong_lines_stay_separate(fixtures):
    run = run_check(*fixtures("three_stale", after_lists=shift("toc", 3)))
    findings = rule(run, "contents.pages").findings
    assert len(findings) == 3 and not any(f.details for f in findings)


def test_list_of_tables_never_updated_is_one_finding(fixtures):
    run = run_check(*fixtures("stale_tables", after_lists=shift("lot", 5)))
    (f,) = rule(run, "table.list").findings
    assert f.observed.startswith("5 of 5 lines show the wrong page")


def test_fix_for_contents_covers_contents_typed_by_hand():
    fix = next(r for r in load_rulebook().rules if r["id"] == "contents.pages")["fix"]
    assert "Update Field" in fix and "typed by hand" in " ".join(fix.split())


def roman_references(label):
    return dict(after_lists=relabel("REFERENCES", label), pdf_options=dict(labels=lambda n, x: label if n == LAST else x))


def front_pages():
    pages = lay_out(clean_items())
    return pages.body - pages.front


def test_references_may_carry_on_the_roman_numbers(fixtures):
    from fake_pdf import ROMAN

    label = ROMAN[front_pages() + 1]
    files = fixtures("roman_references", **roman_references(label))
    assert run_check(*files).by_outcome("failed") == []

    strict = load_rulebook()
    next(r for r in strict.rules if r["id"] == "pages.body-sequence")["params"]["roman_references"] = False
    (f,) = rule(run_rulebook(read_report(*files), strict), "pages.body-sequence").findings
    assert f.observed == f"Page is numbered {label}"


def test_a_roman_number_that_does_not_carry_on_is_still_reported(fixtures):
    run = run_check(*fixtures("roman_references_wrong", **roman_references("ii")))
    assert len(rule(run, "pages.body-sequence").findings) == 1


def test_contents_page_needs_no_number_of_its_own(fixtures):
    pages = lay_out(clean_items())
    contents = next(n for n in range(LAST) if pages.page_label(n) == "iii")
    run = run_check(*fixtures("contents_unnumbered", pdf_options=dict(labels=lambda n, x: "" if n == contents else x)))
    assert rule(run, "pages.front-roman").outcome == "passed"


def test_front_pages_without_a_batch_say_so(fixtures):
    def change(items):
        next(x for x in items if x.get("text", "").startswith("BATCH"))["text"] = "NOVEMBER 2027"

    result = rule(run_check(*fixtures("no_batch", change=change), batch="2023-2028"), "cover.batch")
    assert result.outcome == "couldnt_check" and "do not state a batch" in result.reason


def test_many_uncited_references_are_one_finding(fixtures, every_rule):
    more = [dict(t="ref", text=f"[{n}] B. Author, \u201cUnused book {n},\u201d Example Press, 2020.") for n in range(7, 14)]
    (f,) = rule(run_check(fixtures("uncited", change=add_after("r6", *more))[0], rulebook=every_rule), "references.match").findings
    assert f.observed.startswith("7 of 13 references are never cited") and f.severity == "warning"


def test_the_faults_the_reviewer_found_are_caught_with_hand_made_headings(fixtures):
    """An unmentioned figure, a chapter ending in a table and a one-page chapter, without Heading styles."""
    def one_page(items):
        items[:] = [x for x in items if not str(x.get("id", "")).startswith(
            ("q5.", "s5.", "p5.", "mf5", "fig5", "cf5", "mt5", "ct5", "tab5"))]

    change = both(replace("mf4", "Figure 4.1 shows", "The figure shows"), one_page, remove("end3"),
                  add_after("q3.4.3", dict(t="p", text="Table 3.2 lists the remaining names that are used here."),
                            dict(t="cap", text="Table 3.2 Names"), dict(t="table", rows=[["A", "B"], ["1", "2"]])))
    run = run_check(*fixtures("reviewed", change=change, options=dict(styles=False)))
    got = {r.rule["id"]: (r.severity, len(r.findings)) for r in run.by_outcome("failed")}
    assert got == {"figure.mentioned": ("error", 1), "chapter.ending": ("warning", 1), "pages.chapter-length": ("warning", 1)}
