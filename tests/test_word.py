"""The same promises with files written and exported by Microsoft Word. Skipped without Word."""
import sys
from pathlib import Path

import pytest

from reportcheck.cli import run_check

pytestmark = pytest.mark.word


@pytest.fixture(scope="module")
def word_reports(tmp_path_factory):
    if sys.platform != "win32":
        pytest.skip("needs Windows")
    pytest.importorskip("win32com.client")
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
    except OSError:
        pytest.skip("Microsoft Word is not installed")
    from build_fixtures import build
    from word_tools import finish, word

    def no_lists(items):
        items[:] = [x for x in items if x["t"] not in ("lof", "lot") and x.get("id") not in ("lof", "lot")]

    out = tmp_path_factory.mktemp("word")
    source, _ = build(out, "source", change=no_lists, options=dict(word_toc=True))
    with word() as app:
        finish(app, source, out / "clean.docx")
        finish(app, source, out / "hard.docx", harder=True)
    return out


def test_clean_report_from_word_has_no_errors(word_reports):
    run = run_check(word_reports / "clean.docx", word_reports / "clean.pdf", batch="2023-2028")
    assert [(f.rule_id, f.observed) for f in run.errors] == []
    assert {f.rule_id for f in run.warnings} <= {"pages.total"}


@pytest.mark.parametrize("name", ["clean", "hard"])
def test_pages_agree_with_word(word_reports, name):
    """Pass mark: 97% of paragraphs located, 99% of those on the right page, every heading right."""
    sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
    from measure_alignment import measure

    m = measure(word_reports / f"{name}.docx")
    assert m["verdict"] == "match"
    assert m["located"] >= 0.97 * m["paragraphs"]
    assert m["right_page"] >= 0.99 * m["located"]
    assert m["headings_right"] == m["headings"] == 31
