"""One self-contained HTML page: what is wrong, grouped by rule, worst first."""
from __future__ import annotations

from html import escape

from .score import score

SHOWN = 5
CSS = """
:root{--ink:#1d2430;--soft:#5a6472;--line:#dde1e7;--bg:#f6f7f9;--card:#fff;--error:#b3261e;--warn:#8a5a00;--ok:#1e6b3a;--mark:#ffe08a}
@media(prefers-color-scheme:dark){:root{--ink:#e8eaee;--soft:#a5adba;--line:#343b47;--bg:#14171c;--card:#1d2129;--error:#ff8a80;--warn:#f0bd5b;--ok:#7fd09a;--mark:#6b5200}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:32px 20px 64px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 12px}
h3{font-size:16px;margin:0}p{margin:6px 0}.soft{color:var(--soft)}.small{font-size:14px}
.top{display:flex;gap:24px;align-items:center;flex-wrap:wrap;margin:20px 0}.score{font-size:44px;font-weight:650;line-height:1}
.note{border-left:4px solid var(--warn);background:var(--card);padding:10px 14px;margin:12px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px;margin:12px 0}
.head{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}.tag{font-size:13px;font-weight:650}
.error .tag{color:var(--error)}.warning .tag{color:var(--warn)}ul{list-style:none;padding:0;margin:12px 0 0}
li{border-top:1px solid var(--line);padding:10px 0}li:last-child{padding-bottom:0}.snip{color:var(--soft);font-size:14px;overflow-wrap:anywhere}
summary{cursor:pointer;padding:8px 0}table{width:100%;border-collapse:collapse;font-size:15px}td{border-top:1px solid var(--line);padding:8px 12px 8px 0;vertical-align:top}
td:first-child{width:42%}.fix{margin-top:14px;padding:10px 12px;background:var(--bg);border-radius:6px}
.place{font-weight:650}mark{background:var(--mark);color:inherit;padding:0 2px;border-radius:3px}
.sum{display:flex;gap:12px 40px;flex-wrap:wrap}.sum ul{margin:4px 0 0}.sum li{border:0;padding:3px 0}a{color:inherit}
"""


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _place(f):
    return escape(f.location.text[0].upper() + f.location.text[1:])


def _quote(f):
    """The report's own words, with the ones at fault highlighted."""
    text, mark = f.location.snippet, " ".join(f.mark.split())
    if not text:
        return ""
    start = text.find(mark) if mark else -1
    if start < 0:
        shown = escape(text)
    else:
        end = start + len(mark)
        shown = f"{escape(text[:start])}<mark>{escape(text[start:end])}</mark>{escape(text[end:])}"
    return f'<div class="snip">{shown}</div>'


def _finding(f, say_problem, say_expected):
    out = [f'<div class="place">{"First one: " if f.details else ""}{_place(f)}</div>']
    if say_problem:
        out.append(f"<div>{escape(f.observed)}</div>")
    if say_expected:
        out.append(f"<div>Should be: {escape(f.expected)}</div>")
    if f.details:
        lines = "".join(f"<div>{escape(d)}</div>" for d in f.details)
        out.append(f'<details class="small"><summary>Show all {len(f.details)}</summary>{lines}</details>')
    else:
        out.append(_quote(f))
    return f"<li>{''.join(out)}</li>"


def _card(result):
    """Problem, then each place, then the fix. Anything true of every place is said once, at the top."""
    fs = sorted(result.findings, key=lambda f: f.severity != "error")
    same_problem = len(fs) > 1 and len({f.observed for f in fs}) == 1
    same_expected = len({f.expected for f in fs}) == 1
    top = f"<p>{escape(fs[0].observed)}</p>" if same_problem else ""
    top += f"<p>Should be: {escape(fs[0].expected)}</p>" if same_expected else ""
    items = [_finding(f, not same_problem, not same_expected) for f in fs]
    more = (f"<details><summary>Show {len(fs) - SHOWN} more places</summary><ul>{''.join(items[SHOWN:])}</ul></details>"
            if len(fs) > SHOWN else "")
    count = f'<span class="tag">{_plural(len(fs), "place")}</span>' if len(fs) > 1 else ""
    rule = result.rule
    return (f'<section class="card {result.severity}" id="{escape(rule["id"])}"><div class="head"><h3>{escape(rule["problem"])}</h3>{count}</div>'
            f"{top}<ul>{''.join(items[:SHOWN])}</ul>{more}"
            f'<p class="fix"><strong>How to fix:</strong> {escape(rule["fix"])}</p>'
            f'<p class="small soft">Rule: {escape(rule["title"])} ({escape(rule["id"])}, from {escape(", ".join(rule["source"]))})</p></section>')


def _summary(name, results):
    rows = "".join(f'<li><a href="#{escape(r.rule["id"])}">{escape(r.rule["problem"])}</a>'
                   + (f" ({len(r.findings)})" if len(r.findings) > 1 else "") + "</li>" for r in results)
    return f"<div><strong>{name}</strong><ul>{rows}</ul></div>" if results else ""


def notes(run) -> list[str]:
    """Causes that explain many findings at once, shown above them."""
    doc, out = run.document, []
    if not doc.chapters:
        out.append("No chapters were found, so this may not be a full project report. Rules about chapters could not run.")
    elif not doc.structure_certain:
        out.append("Some chapter titles do not use Word\u2019s Heading 1 style, so the checker had to work out where chapters start. "
                   "Problems that depend on that are listed under \u201cPlease look at\u201d instead of \u201cMust fix\u201d.")
    if doc.converted:
        out.append("This Word file was made by converting a PDF. Its spacing, margins and table lines come from the converter, so they "
                   "were not checked. Upload the Word file the report was written in to check them.")
    if doc.alignment is None:
        out.append("No PDF was given, so nothing about page numbers could be checked.")
    elif doc.alignment.verdict == "mismatch":
        out.append(f"The PDF does not match the Word file: only {doc.alignment.matched_share:.0%} of the words agree. "
                   "Export the PDF again from this Word file.")
    elif doc.alignment.verdict == "partial":
        out.append(f"The PDF and the Word file differ in places ({doc.alignment.matched_share:.0%} of the words agree), so page "
                   "problems are shown as warnings. Export the PDF again.")
    elif doc.alignment.missing and doc.converted:
        out.append(f"{_plural(doc.alignment.missing, 'paragraph')} read differently in the converted Word file and in the PDF, so page "
                   "problems are shown as warnings.")
    elif doc.alignment.missing:
        out.append(f"{_plural(doc.alignment.missing, 'paragraph')} of the Word file could not be found in the PDF, so the PDF may be an "
                   "older export. Page problems are shown as warnings. Export the PDF again.")
    return out


def ordered(results):
    """Errors first, then the rules with most findings."""
    return sorted(results, key=lambda r: (r.severity != "error", -len(r.findings)))


def render_html(run, name="report") -> str:
    s, doc = score(run), run.document
    failed = ordered(run.by_outcome("failed"))
    errors = [r for r in failed if r.severity == "error"]
    warnings = [r for r in failed if r.severity == "warning"]
    couldnt, passed, nothing = (run.by_outcome(k) for k in ("couldnt_check", "passed", "nothing_to_check"))
    big = f"{s.percent}%" if s.percent is not None else "No score"
    explain = (f"{s.passed} of {s.ran} checks passed." if s.percent is not None else
               f"Only {s.ran} of {s.relevant} checks could run, too few for a fair score.")
    if s.percent is not None and couldnt:
        explain += f" {_plural(len(couldnt), 'check')} could not run and {'is' if len(couldnt) == 1 else 'are'} not counted."
    facts = [_plural(len(doc.chapters), "chapter"), _plural(sum(c.kind == "figure" for c in doc.captions)
                                                              + sum(p.scope == "chapters" for p in doc.uncaptioned_figures), "figure"),
             _plural(sum(c.kind == "table" for c in doc.captions)
                     + sum(t.scope == "chapters" for t in doc.uncaptioned_tables), "table"), _plural(len(doc.equations), "equation")]
    if doc.pages:
        facts.insert(0, _plural(len(doc.pages), "page"))
    parts = [f"<h1>{escape(name)}</h1>", f'<p class="soft">Checked against {escape(run.rulebook.name)} ({escape(run.rulebook.status)}). '
             f'Found {", ".join(facts)}.</p>',
             f'<div class="top"><div class="score">{big}</div><div><strong>{_plural(len(run.errors), "error")}, '
             f'{_plural(len(run.warnings), "warning")}</strong><p>{explain}</p>'
             '<p class="small soft">This covers the automated checks only. It does not judge the content, and approval is up to faculty.</p>'
             "</div></div>"]
    parts += [f'<div class="note">{escape(n)}</div>' for n in notes(run)]
    if failed:
        parts.append(f'<div class="card sum">{_summary("Must fix", errors)}{_summary("Please look at", warnings)}</div>')
    if errors:
        parts += ["<h2>Must fix</h2>", *map(_card, errors)]
    if warnings:
        parts += ["<h2>Please look at</h2>", '<p class="soft">The checker is not certain about these, or faculty may allow them.</p>',
                  *map(_card, warnings)]
    if couldnt:
        parts.append("<h2>Could not be checked</h2><div class=card><table>" + "".join(
            f"<tr><td>{'<br>'.join(escape(r.rule['title']) for r in couldnt if r.reason == why)}</td><td>{escape(why)}</td></tr>"
            for why in dict.fromkeys(r.reason for r in couldnt)) + "</table></div>")
    if passed:
        parts.append(f"<h2>Passed ({len(passed)})</h2><p>{escape('; '.join(r.rule['title'] for r in passed))}.</p>")
    if nothing:
        parts.append("<h2>Not relevant to this report</h2><table>" + "".join(
            f"<tr><td>{escape(r.rule['title'])}</td><td>{escape(r.reason)}</td></tr>" for r in nothing) + "</table>")
    if run.rulebook.off:
        parts.append(f"<h2>Switched off</h2><p>{escape('; '.join(r['title'] for r in run.rulebook.off))}.</p>")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(name)} - ReportGuard</title><style>{CSS}</style></head><body><main>{''.join(parts)}</main></body></html>")
