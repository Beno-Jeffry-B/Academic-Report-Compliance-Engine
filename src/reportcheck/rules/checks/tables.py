from ..base import Finding, NothingToCheck, check, where


@check("table_borders", needs_original=True)
def table_borders(doc):
    tables = [t for t in doc.tables if not t.is_layout and t.scope in ("chapters", "appendix") and t.total_edges]
    if not doc.chapters:
        tables = [t for t in doc.tables if not t.is_layout and t.total_edges]
    if not tables:
        raise NothingToCheck("No tables were found.")
    for t in tables:
        if not t.missing_edges:
            continue
        none = t.missing_edges == t.total_edges
        # Lines only partly missing may be a deliberate style, so that is never an error.
        yield Finding("This table has no visible borders." if none else
                      f"Some lines of this table are missing ({t.missing_edges} of its {t.total_edges} cell edges).",
                      "A visible line around every cell", where(doc, t), none and t.borders_certain)
