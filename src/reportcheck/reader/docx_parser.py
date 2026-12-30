"""Reads the Word file into the model. Facts only; no guessing about structure here."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from lxml import etree

from .errors import ReaderError
from .model import Document, Image, Paragraph, Run, Section, Table
from .style_resolver import StyleResolver, is_on, val, w

M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
O = "{urn:schemas-microsoft-com:office:office}"
SKIP = {w("del"), w("moveFrom"), w("instrText"), w("delText"), w("rPr"), w("pPr"), MC + "Fallback",
        w("txbxContent")}
MAX_XML = 200 * 1024 * 1024
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)


def _roman(n: int) -> str:
    out = ""
    for v, s in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                 (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out, n = out + s, n - v
    return out


def _letter(n: int) -> str:
    return chr(96 + (n - 1) % 26 + 1) * ((n - 1) // 26 + 1)


class Numbering:
    """Replays Word's automatic numbering so labels such as "2.1" are known."""

    def __init__(self, root):
        self.levels, self.nums, self.counters = {}, {}, {}
        if root is None:
            return
        for a in root.findall(w("abstractNum")):
            self.levels[a.get(w("abstractNumId"))] = {
                int(l.get(w("ilvl"))): (val(l.find(w("numFmt"))) or "decimal",
                                        val(l.find(w("lvlText"))) or "",
                                        int(val(l.find(w("start"))) or 1))
                for l in a.findall(w("lvl"))}
        for n in root.findall(w("num")):
            overrides = {int(o.get(w("ilvl"))): int(val(o.find(w("startOverride"))))
                         for o in n.findall(w("lvlOverride")) if o.find(w("startOverride")) is not None}
            self.nums[n.get(w("numId"))] = (val(n.find(w("abstractNumId"))), overrides)

    def next(self, num_id, ilvl) -> tuple[str | None, str]:
        if num_id in (None, "0") or num_id not in self.nums:
            return None, ""
        abstract, overrides = self.nums[num_id]
        levels = self.levels.get(abstract, {})
        if ilvl not in levels:
            return None, ""
        fmt, text, _ = levels[ilvl]
        if fmt == "bullet":
            return "bullet", ""
        key = (num_id if overrides else None, abstract)
        counts = self.counters.setdefault(key, {})
        start = overrides.get(ilvl, levels[ilvl][2])
        counts[ilvl] = counts.get(ilvl, start - 1) + 1
        for deeper in [k for k in counts if k > ilvl]:
            del counts[deeper]

        def show(m):
            lvl = int(m.group(1)) - 1
            n = counts.get(lvl, levels.get(lvl, ("", "", 1))[2])
            f = levels.get(lvl, ("decimal", "", 1))[0]
            return {"lowerRoman": _roman(n), "upperRoman": _roman(n).upper(), "lowerLetter": _letter(n),
                    "upperLetter": _letter(n).upper()}.get(f, str(n))

        return fmt, "" if fmt == "none" else re.sub(r"%(\d)", show, text).strip()


class DocxParser:
    def __init__(self, path):
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as e:
            raise ReaderError("This is not a readable .docx file. Save it from Word as .docx and try again.") from e
        if sum(i.file_size for i in self.zip.infolist() if i.filename.endswith(".xml")) > MAX_XML:
            raise ReaderError("The Word file is too large to read safely.")
        self.root = self._xml("word/document.xml")
        if self.root is None:
            raise ReaderError("This .docx has no document inside it. Save it from Word as .docx and try again.")
        themes = [n for n in self.zip.namelist() if re.match(r"word/theme/theme\d*\.xml", n)]
        self.styles = StyleResolver(self._xml("word/styles.xml"), self._xml(themes[0]) if themes else None)
        self.numbering = Numbering(self._xml("word/numbering.xml"))
        rels = self._xml("word/_rels/document.xml.rels")
        self.rels = {} if rels is None else {r.get("Id"): r.get("Target") for r in rels}
        self.paragraphs, self.tables = [], []
        self.section_ends = []  # index of the last paragraph of each section but the final one
        self.field_stack = []  # instruction text of each open complex field

    def _xml(self, name):
        try:
            return etree.fromstring(self.zip.read(name), PARSER)
        except KeyError:
            return None
        except (etree.XMLSyntaxError, zipfile.BadZipFile, RuntimeError) as e:
            raise ReaderError("The Word file is damaged. Open it in Word, save a new copy and try again.") from e

    def parse(self) -> Document:
        blocks = []
        self._blocks(self.root.find(w("body")), blocks)
        sections = [self._section(s) for s in self.root.iter(w("sectPr"))]
        for section, end in zip(sections[1:], self.section_ends):
            section.first_paragraph = end + 1
        return Document(blocks=blocks, paragraphs=self.paragraphs, tables=self.tables, sections=sections,
                        converted=self._converted())

    def _converted(self) -> bool:
        """PDF-to-Word converters such as iLovePDF sign the file's properties."""
        custom = self._xml("docProps/custom.xml")
        return custom is not None and any(
            (p.get("name") or "").lower() == "converter" or re.search(r"ilovepdf|smallpdf|solid ?framework", "".join(p.itertext()), re.I)
            for p in custom)

    def _blocks(self, parent, out, **flags):
        for el in parent:
            if el.tag == w("p"):
                out.append(self._paragraph(el, **flags))
            elif el.tag == w("tbl"):
                out.append(self._table(el))
            elif el.tag == w("sdt"):
                content = el.find(w("sdtContent"))
                if content is not None:
                    self._blocks(content, out, **flags)
            elif el.tag in (w("ins"), w("customXml")):
                self._blocks(el, out, **flags)

    # -- paragraphs ---------------------------------------------------------------------------
    def _paragraph(self, el, in_table=False, in_textbox=False, table_index=None) -> Paragraph:
        ppr = el.find(w("pPr"))
        style_id = val(ppr.find(w("pStyle"))) if ppr is not None else None
        fmt = self.styles.paragraph(ppr)
        list_format, label = self.numbering.next(fmt["num_id"], fmt["ilvl"])
        p = Paragraph(index=len(self.paragraphs), text="", style=self.styles.style_name(style_id),
                      align=fmt["align"], line_spacing=fmt["line_spacing"], space_before=fmt["before"],
                      space_after=fmt["after"], label=label, list_format=list_format,
                      outline_level=fmt["outline"], has_right_tab=fmt["right_tab"],
                      page_break_before=fmt["page_break"], in_table=in_table, in_textbox=in_textbox,
                      table_index=table_index)
        self.paragraphs.append(p)
        if ppr is not None and ppr.find(w("sectPr")) is not None:
            self.section_ends.append(p.index)
        p.in_toc_field = any(i.strip().upper().startswith("TOC") for i in self.field_stack)
        p.toc_bookmark = any((b.get(w("name")) or "").startswith("_Toc") for b in el.iter(w("bookmarkStart")))
        boxes = []
        self._inline(el, p, style_id, boxes)
        p.in_toc_field |= any(i.strip().upper().startswith("TOC") for i in self.field_stack)
        p.text = "".join(r.text for r in p.runs)
        outside = re.sub(r"[\s(){}\[\].\d]", "", p.text)
        p.is_display_math = bool(p.math) and (el.find(f".//{M}oMathPara") is not None or not outside)
        for box in boxes:
            self._blocks(box, [], in_textbox=True)
        return p

    def _inline(self, parent, p, style_id, boxes):
        for el in parent:
            tag = el.tag
            if tag == w("fldChar"):
                kind = el.get(w("fldCharType"))
                if kind == "begin":
                    self.field_stack.append("")
                elif kind == "end" and self.field_stack:
                    self.field_stack.pop()
            elif tag == w("instrText"):
                if self.field_stack:
                    self.field_stack[-1] += el.text or ""
            elif tag in SKIP or not isinstance(tag, str):
                continue
            elif tag == w("r"):
                self._run(el, p, style_id, boxes)
            elif tag in (M + "oMath", M + "oMathPara"):
                p.math += "".join(t.text or "" for t in el.iter(M + "t"))
                if not p.math:
                    p.math = " "
            else:  # hyperlink, fldSimple, ins, smartTag, sdt, ...
                self._inline(el, p, style_id, boxes)

    def _run(self, el, p, style_id, boxes):
        rpr = el.find(w("rPr"))
        if rpr is not None and is_on(rpr.find(w("vanish"))):
            return
        text = ""
        for child in el:
            tag = child.tag
            if tag == w("t"):
                text += child.text or ""
            elif tag in (w("tab"), w("ptab")):
                text += "\t"
            elif tag in (w("br"), w("cr")):
                if child.get(w("type")) == "page":
                    p.page_break_before = p.page_break_before or not p.text and not text.strip()
                text += "\n"
            elif tag == w("noBreakHyphen"):
                text += "-"
            elif tag in (w("fldChar"), w("instrText")):
                self._inline([child], p, style_id, boxes)
            elif tag in (w("drawing"), w("pict"), w("object")):
                self._drawing(child, p, boxes)
            elif tag == MC + "AlternateContent":
                choice = child.find(MC + "Choice")
                for d in (choice if choice is not None else []):
                    self._drawing(d, p, boxes)
        if text:
            f = self.styles.run(rpr, style_id)
            p.runs.append(Run(text, f["font"], f["size"], f["bold"], f["italic"]))

    def _drawing(self, el, p, boxes):
        boxes += list(el.iter(w("txbxContent")))
        ole = el.find(f".//{O}OLEObject")
        if ole is not None and (ole.get("ProgID") or "").startswith("Equation"):
            p.math += " "  # MathType / Equation 3.0: contents unreadable, presence is certain
            return
        uris = " ".join(g.get("uri") or "" for g in el.iter(A + "graphicData"))
        has_picture = "picture" in uris or el.find(".//{*}blip") is not None or el.find(".//{*}imagedata") is not None
        if has_picture:
            kind = "picture"
        elif "chart" in uris or "diagram" in uris:
            kind = "chart"
        elif "wordprocessingGroup" in uris or "wordprocessingCanvas" in uris:
            kind = "shapes"
        else:
            return  # a lone text box or line is not a figure
        ext = el.find(f".//{WP}extent")
        size = [int(ext.get(k)) / 914400 for k in ("cx", "cy")] if ext is not None else (2.0, 2.0)
        p.images.append(Image(*size, floating=el.find(f".//{WP}anchor") is not None, kind=kind))

    # -- tables -------------------------------------------------------------------------------
    def _table(self, el) -> Table:
        t = Table(index=len(self.tables), paragraphs=[], rows=[])
        self.tables.append(t)
        cells = []  # rows of (cell element, column start, span)
        for tr in el.iter(w("tr")):
            if next(tr.iterancestors(w("tbl"))) is not el:
                continue
            row, texts, col = [], [], 0
            for tc in tr.iter(w("tc")):
                if next(tc.iterancestors(w("tr"))) is not tr:
                    continue
                first = len(self.paragraphs)
                self._blocks(tc, [], in_table=True, table_index=t.index)
                mine = self.paragraphs[first:]
                t.paragraphs += mine
                texts.append(" ".join(p.text.strip() for p in mine).strip())
                span = int(val(tc.find(f"{w('tcPr')}/{w('gridSpan')}")) or 1)
                row.append((tc, col, span))
                col += span
            cells.append(row)
            t.rows.append(texts)
        self._borders(el, cells, t)
        images = [i for p in t.paragraphs for i in p.images]
        words = sum(len(p.text.split()) for p in t.paragraphs)
        math = any(p.math for p in t.paragraphs)
        unbordered = t.missing_edges > t.total_edges / 2
        t.is_layout = (math and len(t.rows) == 1) or (bool(images) and unbordered and words < 40)
        return t

    def _borders(self, tbl, cells, t):
        """Counts cell edges with no visible line. An edge shared by two cells needs only one."""
        tblpr = tbl.find(w("tblPr"))
        style = val(tblpr.find(w("tblStyle"))) if tblpr is not None else None
        borders, conditional = self.styles.table_style_borders(style)
        direct = tblpr.find(w("tblBorders")) if tblpr is not None else None
        if direct is not None:
            borders.update({e.tag.split("}")[1]: e for e in direct})
        t.borders_certain = not conditional
        alias = {"start": "left", "end": "right"}
        visible_edges: dict = {}
        last_row = len(cells) - 1
        for r, row in enumerate(cells):
            for tc, col, span in row:
                pr = tc.find(w("tcPr"))
                own = pr.find(w("tcBorders")) if pr is not None else None
                own = {} if own is None else {alias.get(e.tag.split("}")[1], e.tag.split("}")[1]): e for e in own}
                merged_down = pr is not None and pr.find(w("vMerge")) is not None
                width = max((c + s for _, c, s in row), default=1)
                edges = [("top", ("h", r, c), r == 0) for c in range(col, col + span)]
                edges += [("bottom", ("h", r + 1, c), r == last_row) for c in range(col, col + span)]
                edges += [("left", ("v", r, col), col == 0), ("right", ("v", r, col + span), col + span == width)]
                for side, key, outer in edges:
                    source = own.get(side)
                    if source is None:
                        name = side if outer else ("insideH" if side in ("top", "bottom") else "insideV")
                        source = borders.get(name)
                        if source is None and outer:
                            source = borders.get({"left": "start", "right": "end"}.get(side, side))
                    seen = self._visible(source) or (merged_down and not outer and side in ("top", "bottom"))
                    visible_edges[key] = visible_edges.get(key, False) or seen
        t.total_edges = len(visible_edges)
        t.missing_edges = sum(not v for v in visible_edges.values())

    @staticmethod
    def _visible(el) -> bool:
        return (el is not None and val(el) not in (None, "nil", "none")
                and (val(el, "color") or "auto").upper() != "FFFFFF" and val(el, "sz") != "0")

    # -- page setup ---------------------------------------------------------------------------
    def _section(self, s) -> Section:
        mar, size, num = s.find(w("pgMar")), s.find(w("pgSz")), s.find(w("pgNumType"))
        margins = tuple(round(int(float(val(mar, k) or 0)) / 1440, 2) if mar is not None else 1.0
                        for k in ("left", "right", "top", "bottom"))
        has_page = False
        for ref in list(s.findall(w("footerReference"))) + list(s.findall(w("headerReference"))):
            target = self.rels.get(ref.get(R + "id"))
            part = self._xml("word/" + target.lstrip("/").removeprefix("word/")) if target else None
            if part is None:
                continue
            instr = " ".join([i.text or "" for i in part.iter(w("instrText"))]
                             + [f.get(w("instr")) or "" for f in part.iter(w("fldSimple"))])
            has_page |= bool(re.search(r"\bPAGE\b", instr, re.I))
        return Section(margins, val(size, "orient") == "landscape", val(num, "fmt"), has_page)


def parse_docx(path: str | Path) -> Document:
    return DocxParser(path).parse()
