"""Layout C: the annual statement of a loan account ('Jahreskontoauszug für den Zeitraum
01.01.2024 - 31.12.2024'). One line per booking (BookingLineFormat), the balances without time
and statement number: 'Kontostand am 01.01.2024' is the balance before the period (stored for the
end of the previous day), 'Kontostand am 31.12.2024' the one at its end. A statement without
bookings may print only the closing balance; the opening balance is then the same."""
from __future__ import annotations

import datetime
import re

from .booking_line_format import BookingLineFormat
from .pdf_document import PdfDocument
from .statement_balance import StatementBalance
from .statement_parser import StatementParser


class LoanStatementParser(StatementParser):
    LAYOUT = "C"
    KIND = "loan"
    KIND_IS_CERTAIN = True    # it names the granted loan ('Bewilligtes Darlehen')
    HEADER_WORDS = ("Datum", "Erläuterung", "Betrag", "EUR")
    AMOUNT = BookingLineFormat.AMOUNT
    TITLE = re.compile(rf"Jahreskontoauszug für den Zeitraum ({StatementParser.DATE}) - ({StatementParser.DATE}) "
                       r"Seite (\d+) von (\d+)")
    LOAN_MARK = "Bewilligtes Darlehen"
    BALANCE = re.compile(rf"^Kontostand am ({StatementParser.DATE})$")

    @classmethod
    def matches(cls, document: PdfDocument) -> bool:
        return super().matches(document) and cls.LOAN_MARK in document.text()

    def _title_fields(self, match: re.Match) -> dict:
        start, end = (self._date(match.group(i), "Titel") for i in (1, 2))
        return {"year": end.year, "start": start, "end": end}

    def _date_line(self, text, where):
        parts = BookingLineFormat.split(text)
        if parts is None:
            raise self._error(f"{where}: erwartet 'Datum Buchungstext [/ Wert: Datum]'")
        return self._date(parts[0], where), parts[1], parts[2]

    def _balance(self, text, cents, where, title, opening):
        m = self.BALANCE.match(text)
        day = self._date(m.group(1), where) if m else None
        if day == title["start"] and opening is None:
            return "opening", StatementBalance(day - datetime.timedelta(days=1), cents, text)
        if day == title["end"]:
            return "closing", StatementBalance(day, cents, text)
        raise self._error(f"{where}: Kontostand weder zum Beginn ({title['start']}) noch zum Ende "
                          f"({title['end']}) des Zeitraums")

    def _complete_balances(self, title, opening, closing, blocks):
        if opening is None and closing is not None and not blocks:
            opening = StatementBalance(title["start"] - datetime.timedelta(days=1), closing.cents,
                                       "(ohne Buchungen: Anfangssaldo = Endsaldo)")
        return super()._complete_balances(title, opening, closing, blocks)

    def _period(self, title, opening, closing):
        return title["start"], title["end"]
