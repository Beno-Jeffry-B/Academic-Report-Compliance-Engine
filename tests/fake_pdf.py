"""A tiny page layout engine, so PDF rules can be tested without Word. Not a Word replica."""
from __future__ import annotations

import textwrap
from pathlib import Path

import pymupdf

LINES, WIDTH = 34, 78
ROMAN = ["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]


class Pages:
    def __init__(self):
        self.pages: list[list[str]] = [[]]
        self.start: dict[int, int] = {}
        self.front = self.body = None

    def new(self):
        self.pages.append([])

    def add(self, line, right=None):
        if len(self.pages[-1]) >= LINES:
            self.new()
        self.pages[-1].append((line, right))

    def page_label(self, page):
        if self.body is not None and page >= self.body:
            return str(page - self.body + 1)
        if self.front is not None and page >= self.front:
            return ROMAN[page - self.front + 1]
        return ""

    def label(self, item):
        return self.page_label(self.start[item])


def lay_out(items) -> Pages:
    out = Pages()
    for i, it in enumerate(items):
        t = it["t"]
        if t == "h1":
            out.new()
            if out.front is None:
                out.front = len(out.pages) - 1
            if it["id"].startswith("ch") and out.body is None:
                out.body = len(out.pages) - 1
        need = {"h2": 4, "h3": 4, "cap": 2, "fig": 12, "table": 6}.get(t, 1)
        if len(out.pages[-1]) + need > LINES:
            out.new()
        out.start[i] = len(out.pages) - 1
        if t in ("toc", "lof", "lot"):
            for _, text, page in it.get("entries") or [(1, "x", "1")] * (28 if t == "toc" else 5):
                out.add(text, page)
        elif t == "fig":
            for _ in range(11):
                out.add("")
        elif t == "table":
            for row in it["rows"]:
                out.add("    ".join(row))
        elif t == "eq":
            if it.get("next_line"):
                out.add(it["math"])
                out.add(f"({it['number']})")
            elif it.get("no_tab"):
                out.add(f"{it['math']}  ({it['number']})")
            else:
                out.add(it["math"], f"({it['number']})" if it.get("number") else None)
        else:
            text = it.get("text") or "".join(r["text"] for r in it["runs"])
            if it.get("style") == "List Bullet":
                text = "\u2022 " + text
            for para in text.split("\n"):
                for line in textwrap.wrap(para, WIDTH) or [""]:
                    out.add(line)
    return out


def write_pdf(items, path, labels=None) -> Path:
    """labels: function(physical page index, normal label) -> label to print."""
    pages, pdf = lay_out(items), pymupdf.open()
    for n, lines in enumerate(pages.pages):
        page = pdf.new_page(width=612, height=792)
        y = 90
        for line, right in lines:
            if line:
                page.insert_text((90, y), line, fontsize=9.5)
            if right:
                w = pymupdf.get_text_length(right, fontsize=9.5)
                page.insert_text((522 - w, y), right, fontsize=9.5)
            y += 18
        label = pages.page_label(n)
        label = labels(n, label) if labels else label
        if label:
            page.insert_text((300, 756), label, fontsize=9.5)
    pdf.save(path)
    pdf.close()
    return Path(path)
