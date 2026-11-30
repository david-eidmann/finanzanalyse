"""Which layout a PDF has - read from its content (title and column header), never from the file
name. A PDF without a statement title is a bank letter and is skipped, not parsed."""
from __future__ import annotations

from .giro_statement_parser_a import GiroStatementParserA
from .giro_statement_parser_b import GiroStatementParserB
from .loan_statement_parser import LoanStatementParser
from .not_a_statement_error import NotAStatementError
from .pdf_document import PdfDocument
from .statement_error import StatementError
from .statement_parser import StatementParser


class LayoutDetector:
    PARSERS: tuple[type[StatementParser], ...] = (GiroStatementParserA, GiroStatementParserB, LoanStatementParser)

    def parser_for(self, document: PdfDocument) -> StatementParser:
        if not any(document.pages):
            raise NotAStatementError(f"{document.name}: kein Kontoauszug erkennbar, das PDF enthält keinen Text "
                                     "(Scan oder Grafik) - übersprungen; falls es doch ein Auszug ist, Gunnar, "
                                     "bitte als PDF aus dem ePostfach des Online-Bankings laden")
        hits = [cls for cls in self.PARSERS if cls.matches(document)]
        if len(hits) == 1:
            return hits[0]()
        if len(hits) > 1:
            raise StatementError(f"{document.name}: passt zu mehreren Auszugs-Layouts "
                                 f"({', '.join(c.LAYOUT for c in hits)})")
        first_page = [line.text for line in document.pages[0]]
        if any(cls.TITLE.search(text) for cls in self.PARSERS for text in first_page):
            raise StatementError(f"{document.name}: Kontoauszug in unbekanntem Layout (Spaltenkopf nicht erkannt) - "
                                 "nicht importiert")
        raise NotAStatementError(f"{document.name}: kein Kontoauszug (Schreiben der Bank ohne Buchungen) - "
                                 "übersprungen")
