"""Sparkasse PDF statements (giro statement layouts A and B, loan annual statement) as an importer
of the ImportService: read the text with positions, detect the layout from the content, parse,
check that the bookings add up to the closing balance, hand over bookings and both balances.

Every PDF is sniffed as ours (the format of a PDF is only visible after reading its text); a bank
letter is refused as 'kein Kontoauszug' and imports nothing."""
from __future__ import annotations

from pathlib import Path

from ..account_identity import AccountIdentity
from ..bank_file_importer import BankFileImporter
from ..parsed_balance import ParsedBalance
from ..parsed_booking import ParsedBooking
from ..parsed_file import ParsedFile
from .layout_detector import LayoutDetector
from .pdf_text_extractor import PdfTextExtractor
from .statement import Statement
from .statement_booking import StatementBooking
from .statement_check import StatementCheck


class SparkassePdfImporter(BankFileImporter):
    FORMAT = "sparkasse_pdf_statement"
    SOURCE = "pdf"
    CONTENT_RANK = 10
    LABEL = "Sparkasse PDF-Kontoauszug"
    BANK = "Sparkasse"
    PDF_MAGIC = b"%PDF-"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return cls.PDF_MAGIC in head[:1024]   # the PDF standard allows junk before the header

    def parse(self, path: Path) -> ParsedFile:
        path = Path(path)
        document = PdfTextExtractor().read(path)
        statement = LayoutDetector().parser_for(document).parse(document)
        StatementCheck().verify(statement, path.name)
        return self.parsed_file(statement)

    def parsed_file(self, statement: Statement) -> ParsedFile:
        ref = statement.label
        return ParsedFile(
            format=self.FORMAT,
            identity=AccountIdentity(self.BANK, statement.account_number, statement.kind, statement.iban,
                                     kind_is_certain=statement.kind_is_certain),
            bookings=[self._booking(b) for b in statement.bookings],
            balances=[ParsedBalance(statement.opening.balance_date, statement.opening.cents, "Anfangssaldo", ref),
                      ParsedBalance(statement.closing.balance_date, statement.closing.cents, "Endsaldo", ref)],
            # an annual statement has no number: it takes part in the matching like an export (the
            # 'statements add up' rule needs year and number), and in no statement-number gap check
            statement_year=statement.year if statement.number is not None else None,
            statement_no=statement.number,
            period_start=statement.period_start, period_end=statement.period_end)

    @staticmethod
    def _booking(b: StatementBooking) -> ParsedBooking:
        return ParsedBooking(line=b.number, page=b.page, booking_date=b.booking_date, amount_cents=b.amount_cents,
                             raw=b.raw, value_date=b.value_date, value_date_raw=b.value_date_raw,
                             booking_text=b.booking_text, purpose=b.purpose, counterparty_name=b.counterparty_name,
                             creditor_id=b.creditor_id)
