# ReportGuard (proof of concept)

Checks a student project report (Word file, plus the PDF exported from it) against the college
formatting rules and says what is wrong, where, and how to fix it. Plain Python; no AI.

## Install
Python 3.11 or newer.

    python -m venv .venv
    .venv\Scripts\activate
    pip install -e .[dev]

On a PC with Microsoft Word, `pip install -e .[dev,word]` also enables the tests that use Word.

## Run

    reportcheck report.docx report.pdf --batch 2023-2028 --html result.html
    python demo/upload_page.py            (then open http://127.0.0.1:8765)

The PDF is optional, but without it nothing about page numbers can be checked. Export it from the
same Word file with File > Save As > PDF. Use the Word file the report was written in: in one converted from a PDF,
spacing, margins and table lines are not checked. Add `--json` for machine-readable findings.
The command returns 0 for no errors, 1 for errors, 2 for a file it could not read.

## Test

    pytest                                (add -m "not word" to skip the slower Word tests)

To finish sooner, run `pytest tests/test_word.py`, `pytest tests/test_rules.py` and `pytest --ignore=tests/test_word.py
--ignore=tests/test_rules.py` in three terminals. Only the first one starts Word, in its own hidden window.

    python tests/build_fixtures.py        (writes every test report, and demo_mistakes, to tests/fixtures/generated)
    python tools/measure_alignment.py my.docx     (compares our page numbers with Word's own)

## Where things are
- `rulebooks/psg-amcs-v1.yaml`: the rules, their severity and what each meeting note became. Change values here.
  `enabled: false` switches a rule off.
- `src/reportcheck/reader/`: Word and PDF to one document model. `aligner.py` matches the two files.
- `src/reportcheck/rules/checks/`: the checks. `rules/base.py` defines severity, certainty and outcomes.
- `src/reportcheck/report/`: the score and the HTML report.
- `corpus/documents/`: put real reports here. Git ignores it. Never commit a real report.
