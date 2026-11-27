"""Layout B of the giro statement (from 11/2021): columns Datum, Erläuterung, Betrag; amounts with
a leading minus; a value date only when it differs from the booking date (BookingLineFormat)."""
from __future__ import annotations

from .booking_line_format import BookingLineFormat
from .giro_statement_parser import GiroStatementParser


class GiroStatementParserB(GiroStatementParser):
    LAYOUT = "B"
    HEADER_WORDS = ("Datum", "Erläuterung", "Betrag", "EUR")
    AMOUNT = BookingLineFormat.AMOUNT

    def _date_line(self, text, where):
        parts = BookingLineFormat.split(text)
        if parts is None:
            raise self._error(f"{where}: erwartet 'Datum Buchungstext [/ Wert: Datum]'")
        return self._date(parts[0], where), parts[1], parts[2]
