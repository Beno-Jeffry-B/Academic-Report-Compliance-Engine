"""Works out the formatting Word will actually show.

Order: document defaults -> paragraph style chain -> character style chain -> direct formatting.
Known simplification: bold/italic toggles are "last one wins", not Word's exclusive-or.
"""
from __future__ import annotations

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def w(tag: str) -> str:
    return f"{{{W}}}{tag}"


def val(el, attr="val"):
    return None if el is None else el.get(w(attr))


def is_on(el) -> bool:
    return el is not None and val(el) not in ("0", "false", "off", "none")


class StyleResolver:
    def __init__(self, styles_root, theme_root=None):
        self.styles = {}
        self.default_para = None
        self.defaults_r = self.defaults_p = None
        if styles_root is not None:
            for s in styles_root.findall(w("style")):
                self.styles[s.get(w("styleId"))] = s
                if s.get(w("type")) == "paragraph" and s.get(w("default")) in ("1", "true"):
                    self.default_para = s.get(w("styleId"))
            self.defaults_r = styles_root.find(f"{w('docDefaults')}/{w('rPrDefault')}/{w('rPr')}")
            self.defaults_p = styles_root.find(f"{w('docDefaults')}/{w('pPrDefault')}/{w('pPr')}")
        self.theme = {}
        if theme_root is not None:
            for kind in ("major", "minor"):
                el = theme_root.find(f".//{{{A}}}{kind}Font/{{{A}}}latin")
                if el is not None:
                    self.theme[kind] = el.get("typeface")

    def chain(self, style_id):
        """Style definitions from the root ancestor down to the style itself."""
        out, seen = [], set()
        while style_id in self.styles and style_id not in seen:
            seen.add(style_id)
            style = self.styles[style_id]
            out.append(style)
            style_id = val(style.find(w("basedOn")))
        return out[::-1]

    def style_name(self, style_id) -> str:
        style = self.styles.get(style_id or self.default_para)
        return (val(style.find(w("name"))) if style is not None else None) or style_id or "Normal"

    def _ppr_layers(self, ppr):
        style_id = val(ppr.find(w("pStyle"))) if ppr is not None else None
        layers = [self.defaults_p]
        layers += [s.find(w("pPr")) for s in self.chain(style_id or self.default_para)]
        layers.append(ppr)
        return [x for x in layers if x is not None]

    def paragraph(self, ppr) -> dict:
        out = dict(align="left", line=240, rule="auto", before=0.0, after=0.0, outline=None,
                   num_id=None, ilvl=0, right_tab=False, page_break=False)
        for layer in self._ppr_layers(ppr):
            jc = val(layer.find(w("jc")))
            if jc:
                out["align"] = {"both": "justify", "distribute": "justify", "start": "left",
                                "end": "right"}.get(jc, jc)
            sp = layer.find(w("spacing"))
            if sp is not None:
                if val(sp, "line"):
                    out["line"] = float(val(sp, "line"))
                    out["rule"] = val(sp, "lineRule") or "auto"
                for key in ("before", "after"):
                    if val(sp, key):
                        out[key] = float(val(sp, key)) / 20
            lvl = val(layer.find(w("outlineLvl")))
            if lvl is not None:
                out["outline"] = int(lvl) + 1 if int(lvl) < 9 else None
            num = layer.find(w("numPr"))
            if num is not None:
                if num.find(w("numId")) is not None:
                    out["num_id"] = val(num.find(w("numId")))
                if num.find(w("ilvl")) is not None:
                    out["ilvl"] = int(val(num.find(w("ilvl"))))
            for tab in layer.findall(f"{w('tabs')}/{w('tab')}"):
                if val(tab) in ("right", "end"):
                    out["right_tab"] = True
            if layer.find(w("pageBreakBefore")) is not None:
                out["page_break"] = is_on(layer.find(w("pageBreakBefore")))
        if out["rule"] == "auto":
            lines = round(out["line"] / 240, 2)
            out["line_spacing"] = f"{lines:g} line" + ("" if lines == 1 else "s")
        else:
            word = "exactly" if out["rule"] == "exact" else "at least"
            out["line_spacing"] = f"{word} {out['line'] / 20:g} pt"
        return out

    def run(self, rpr, para_style_id) -> dict:
        layers = [self.defaults_r]
        layers += [s.find(w("rPr")) for s in self.chain(para_style_id or self.default_para)]
        if rpr is not None:
            layers += [s.find(w("rPr")) for s in self.chain(val(rpr.find(w("rStyle"))))]
            layers.append(rpr)
        out = dict(font=None, size=10.0, bold=False, italic=False)
        for layer in layers:
            if layer is None:
                continue
            fonts = layer.find(w("rFonts"))
            if fonts is not None:
                theme = val(fonts, "asciiTheme")
                if theme:
                    out["font"] = self.theme.get("major" if theme.startswith("major") else "minor")
                elif val(fonts, "ascii"):
                    out["font"] = val(fonts, "ascii")
            if val(layer.find(w("sz"))):
                out["size"] = float(val(layer.find(w("sz")))) / 2
            for key, tag in (("bold", "b"), ("italic", "i")):
                el = layer.find(w(tag))
                if el is not None:
                    out[key] = is_on(el)
        return out

    def table_style_borders(self, style_id) -> tuple[dict, bool]:
        """(borders by edge name, whether some borders only come from conditional formatting)."""
        borders, conditional = {}, False
        for style in self.chain(style_id):
            found = style.find(f"{w('tblPr')}/{w('tblBorders')}")
            if found is not None:
                borders.update({e.tag.split('}')[1]: e for e in found})
            if style.find(f"{w('tblStylePr')}/{w('tcPr')}/{w('tcBorders')}") is not None:
                conditional = True
        return borders, conditional
