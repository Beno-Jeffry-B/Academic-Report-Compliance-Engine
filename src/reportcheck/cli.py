"""reportcheck report.docx [report.pdf] [--batch 2023-2028] [--html out.html] [--json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .reader import ReaderError, read_report
from .report import render_html, score
from .report.html import _plural, notes, ordered
from .rules import DEFAULT_RULEBOOK, RulebookError, load_rulebook, run_rulebook


def run_check(docx, pdf=None, rulebook=DEFAULT_RULEBOOK, batch=None):
    book = load_rulebook(rulebook)
    doc = read_report(docx, pdf)
    doc.expected_batch = batch
    return run_rulebook(doc, book)


def as_json(run) -> str:
    s = score(run)
    return json.dumps({
        "rulebook": run.rulebook.name, "score": s.percent, "ran": s.ran, "relevant": s.relevant,
        "rules": [{"id": r.rule["id"], "outcome": r.outcome, "reason": r.reason, "findings": [
            {"severity": f.severity, "certainty": f.certainty, "observed": f.observed, "expected": f.expected, "fix": f.fix,
             "page": f.location.page, "page_label": f.location.page_label, "section": f.location.section,
             "paragraph": f.location.paragraph, "details": f.details, "snippet": f.location.snippet} for f in r.findings]}
            for r in run.results]}, indent=2, ensure_ascii=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="reportcheck", description="Check a project report against the college rules.")
    ap.add_argument("docx", type=Path)
    ap.add_argument("pdf", type=Path, nargs="?", help="the PDF exported from the same Word file")
    ap.add_argument("--rulebook", type=Path, default=DEFAULT_RULEBOOK)
    ap.add_argument("--batch", help="your batch, e.g. 2023-2028")
    ap.add_argument("--html", type=Path, help="write the readable report here")
    ap.add_argument("--json", action="store_true", help="print every finding as JSON")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        run = run_check(args.docx, args.pdf, args.rulebook, args.batch)
    except (ReaderError, RulebookError) as e:
        print(e, file=sys.stderr)
        return 2
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render_html(run, args.docx.name), encoding="utf-8")
    if args.json:
        print(as_json(run))
    else:
        s = score(run)
        print(f"Score: {s.percent}%" if s.percent is not None else "Score: none (too few checks could run)")
        print(f"{_plural(len(run.errors), 'error')}, {_plural(len(run.warnings), 'warning')}, {s.ran} of {s.relevant} checks ran")
        for n in notes(run):
            print(f"NOTE  {n}")
        for r in ordered(run.by_outcome("failed")):
            print(f"\n{r.severity.upper():8}{r.rule['problem']} [{r.rule['id']}]")
            for f in r.findings[:5]:
                print(f"        - {f.observed} ({f.location.text})")
            if len(r.findings) > 5:
                print(f"        - and {len(r.findings) - 5} more")
        couldnt = run.by_outcome("couldnt_check")
        for why in dict.fromkeys(r.reason for r in couldnt):
            print(f"\nCOULDN'T CHECK  {why}")
            for r in couldnt:
                if r.reason == why:
                    print(f"        - {r.rule['title']}")
    return 1 if run.errors else 0


if __name__ == "__main__":
    sys.exit(main())
