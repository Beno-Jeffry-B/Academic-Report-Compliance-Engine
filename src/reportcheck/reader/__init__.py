from .aligner import align
from .docx_parser import parse_docx
from .errors import ReaderError
from .model import Document
from .pdf_parser import parse_pdf
from .structure import work_out_structure


def read_report(docx, pdf=None) -> Document:
    """Reads the Word file and, when given, the PDF exported from it."""
    doc = work_out_structure(parse_docx(docx))
    if pdf:
        first = doc.sections[0].margins if doc.sections else (1, 1, 1, 1)
        align(doc, parse_pdf(pdf, min(first[2], 1.5) or 1.0, min(first[3], 1.5) or 1.0))
    return doc


__all__ = ["read_report", "ReaderError", "Document"]
