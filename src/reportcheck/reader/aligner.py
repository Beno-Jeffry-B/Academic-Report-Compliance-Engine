"""Matches the Word text to the PDF text, giving every paragraph a real page number.

Method
1. Both files become one long list of normalised words (case, punctuation and ligatures removed).
2. Runs of 4 words that occur exactly once in both lists are anchors. The longest set of anchors
   that is in the same order in both files is kept (longest increasing subsequence), so repeated
   text such as contents entries cannot pull a heading onto the wrong page.
3. The short gaps between anchors are filled with difflib.
4. A paragraph is "located" when at least 60% of its words matched (all of them if it has 3 or
   fewer). Unlocated paragraphs between two located ones on the same page get that page, marked
   as not exact.

Pass mark (see tests/test_aligner.py and tools/measure_alignment.py)
- the pair is accepted at MATCH = 95% of Word words found in the PDF, and the same in reverse;
- between PARTIAL and MATCH page rules still run but can only warn. The same happens when any full
  paragraph of the Word file is missing from the PDF, because the PDF is then probably an old export;
- below PARTIAL the files are treated as different documents and page rules do not run.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher

from .model import Alignment, Document, PdfPage

MATCH, PARTIAL = 0.95, 0.80
N = 4
MAX_GAP = 4_000_000  # cells difflib may compare in one gap


def words_of(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower().replace("\u00ad", "")
    return [t for t in (re.sub(r"[\W_]", "", x) for x in re.split(r"[\s\u2010-\u2015./\-]+", text)) if t]


def _anchors(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    def unique(tokens):
        grams = [tuple(tokens[i:i + N]) for i in range(len(tokens) - N + 1)]
        counts = Counter(grams)
        return {g: i for i, g in enumerate(grams) if counts[g] == 1}

    ua, ub = unique(a), unique(b)
    pairs = sorted((i, ub[g]) for g, i in ua.items() if g in ub)
    # longest increasing subsequence on the PDF position
    tails, tail_idx, prev = [], [], [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        pos = bisect_left(tails, j)
        if pos == len(tails):
            tails.append(j)
            tail_idx.append(k)
        else:
            tails[pos], tail_idx[pos] = j, k
        prev[k] = tail_idx[pos - 1] if pos else -1
    out, k = [], tail_idx[-1] if tail_idx else -1
    while k != -1:
        out.append(pairs[k])
        k = prev[k]
    return out[::-1]


def match_words(a: list[str], b: list[str]) -> dict[int, int]:
    """Index in a -> index in b."""
    matched: dict[int, int] = {}
    last_a = last_b = 0
    for i, j in _anchors(a, b) + [(len(a), len(b))]:
        if i < last_a or j < last_b:  # overlaps the previous anchor
            i, j = max(i, last_a), max(j, last_b)
            if i >= len(a) or j >= len(b) or a[i] != b[j]:
                continue
        gap_a, gap_b = a[last_a:i], b[last_b:j]
        if gap_a and gap_b and len(gap_a) * len(gap_b) <= MAX_GAP:
            for block in SequenceMatcher(None, gap_a, gap_b, autojunk=False).get_matching_blocks():
                for k in range(block.size):
                    matched[last_a + block.a + k] = last_b + block.b + k
        n = 0
        while n < N and i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
            matched[i + n] = j + n
            n += 1
        last_a, last_b = i + n, j + n
    return matched


def align(doc: Document, pages: list[PdfPage]) -> Alignment:
    pdf_words, pdf_page = [], []
    for page in pages:
        for *_, text in page.words:
            for t in words_of(text):
                pdf_words.append(t)
                pdf_page.append(page.number)
    # Text boxes float, so their place in the PDF text is unpredictable; they are left out.
    stream = [p for p in doc.paragraphs if not p.in_textbox]
    tokens, owner, spans = [], [], {}
    for p in stream:
        ts = words_of(p.visible_text)
        spans[p.index] = (len(tokens), len(tokens) + len(ts))
        tokens += ts
        owner += [p.index] * len(ts)
    matched = match_words(tokens, pdf_words)

    located = nonempty = missing = 0
    for p in stream:
        start, end = spans[p.index]
        if start == end:
            continue
        nonempty += 1
        hits = [matched[i] for i in range(start, end) if i in matched]
        p.coverage = len(hits) / (end - start)
        if p.coverage >= (1.0 if end - start <= 3 else 0.6):
            p.page, p.end_page, p.page_exact = pdf_page[hits[0]], pdf_page[hits[-1]], True
            located += 1
        elif end - start >= 8:
            missing += 1
    _fill_gaps(stream)

    share = len(matched) / max(1, len(tokens))
    pdf_share = len(matched) / max(1, len(pdf_words))
    low = min(share, pdf_share)
    verdict = "match" if low >= MATCH else "partial" if low >= PARTIAL else "mismatch"
    result = Alignment(share, pdf_share, located / max(1, nonempty), verdict, missing)
    if verdict == "mismatch":
        for p in stream:
            p.page = p.end_page = None
            p.page_exact = False
    doc.pages, doc.alignment = pages, result
    return result


def _fill_gaps(stream):
    before = None
    pending = []
    for p in stream:
        if not p.page_exact:
            pending.append(p)
            continue
        if before is not None and before.end_page == p.page:
            for q in pending:
                q.page = q.end_page = p.page
        pending, before = [], p
