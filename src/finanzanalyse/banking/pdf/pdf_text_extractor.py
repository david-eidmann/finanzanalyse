"""Reads the words of a text PDF with their positions (pdfplumber) and groups them into lines.

Positions matter: the statement parsers find the amount by its column, not by its place in a
text line, so a number at the end of a purpose line is never taken for the amount. Rotated text
(the bank prints a form number up the margin) is left out."""
from __future__ import annotations

import logging
from pathlib import Path

from ..bank_file_error import BankFileError
from .pdf_document import PdfDocument
from .pdf_line import PdfLine
from .pdf_word import PdfWord

log = logging.getLogger("finanzanalyse.banking.pdf")


class PdfTextExtractor:
    LINE_TOLERANCE = 3.0   # points; words of one line differ by ~1.2 (amounts sit slightly lower)
    # characters of one word share their top exactly; pdfplumber's default (3) lets a stray space
    # a little above a line split a date ('2 4.06.2025')
    CHAR_TOLERANCE = 1.0

    def read(self, path: Path) -> PdfDocument:
        import pdfplumber  # heavy, loaded only when a PDF is read
        from pdfminer.pdfparser import PDFSyntaxError
        from pdfplumber.utils.exceptions import PdfminerException

        path = Path(path)
        try:
            with pdfplumber.open(path) as pdf:
                pages = tuple(self._lines(number, page.extract_words(y_tolerance=self.CHAR_TOLERANCE,
                                                                    extra_attrs=["upright"]))
                              for number, page in enumerate(pdf.pages, start=1))
        except (PDFSyntaxError, PdfminerException) as e:
            raise BankFileError(f"{path.name}: PDF lässt sich nicht lesen ({type(e).__name__}: {e})") from None
        log.debug("%s: %d pages, %d lines", path.name, len(pages), sum(len(p) for p in pages))
        return PdfDocument(path.name, pages)

    def _lines(self, page: int, raw_words: list[dict]) -> tuple[PdfLine, ...]:
        words = sorted((PdfWord(w["text"], w["x0"], w["x1"], w["top"]) for w in raw_words if w["upright"]),
                       key=lambda w: (w.top, w.x0))
        lines: list[list[PdfWord]] = []
        for word in words:
            if lines and word.top - lines[-1][0].top <= self.LINE_TOLERANCE:
                lines[-1].append(word)
            else:
                lines.append([word])
        return tuple(PdfLine(page, group[0].top, tuple(sorted(group, key=lambda w: w.x0))) for group in lines)
