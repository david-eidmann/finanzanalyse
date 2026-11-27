"""Layout A of the giro statement (until 10/2021): columns Datum, Wert, Erläuterung, Betrag;
amounts with a trailing sign ('62,63-', '3.512,11+')."""
from __future__ import annotations

import re

from .giro_statement_parser import GiroStatementParser


class GiroStatementParserA(GiroStatementParser):
    LAYOUT = "A"
    HEADER_WORDS = ("Datum", "Wert", "Erläuterung", "Betrag", "EUR")
    AMOUNT = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}[+-]$")
    FIRST_LINE = re.compile(rf"^({GiroStatementParser.DATE}) ?({GiroStatementParser.DATE}) ?(.*)$")

    def _date_line(self, text, where):
        m = self.FIRST_LINE.match(text)
        if not m or not m.group(3):
            raise self._error(f"{where}: erwartet 'Datum Wert Buchungstext'")
        return self._date(m.group(1), where), m.group(3).strip(), m.group(2)
