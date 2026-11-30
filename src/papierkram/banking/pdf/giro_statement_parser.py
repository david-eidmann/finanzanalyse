"""What the two giro layouts share: the title 'Kontoauszug 8/2020 Seite 1 von 3', the opening
balance 'Kontostand am 31.07.2020, Auszug Nr. 7' (the closing of the previous statement) and the
closing balance 'Kontostand am 31.08.2020 um 20:04 Uhr'."""
from __future__ import annotations

import re

from .statement_balance import StatementBalance
from .statement_parser import StatementParser


class GiroStatementParser(StatementParser):
    KIND = "giro"
    TITLE = re.compile(r"Kontoauszug (\d{1,2})/(\d{4})(?: \(Zweitschrift\))? Seite (\d+) von (\d+)")
    OPENING = re.compile(rf"^Kontostand am ({StatementParser.DATE}), Auszug Nr\. ?(\d{{1,2}})$")
    CLOSING = re.compile(rf"^Kontostand am ({StatementParser.DATE}) um \d{{2}}:\d{{2}} Uhr$")

    def _title_fields(self, match: re.Match) -> dict:
        return {"number": int(match.group(1)), "year": int(match.group(2))}

    def _balance(self, text, cents, where, title, opening):
        m = self.OPENING.match(text)
        if m:
            previous = int(m.group(2))
            if title["number"] > 1 and previous != title["number"] - 1:
                raise self._error(f"{where}: Anfangssaldo aus Auszug Nr. {previous}, erwartet "
                                  f"{title['number'] - 1} (Auszug {title['number']}/{title['year']})")
            return "opening", StatementBalance(self._date(m.group(1), where), cents, text)
        m = self.CLOSING.match(text)
        if m:
            return "closing", StatementBalance(self._date(m.group(1), where), cents, text)
        raise self._error(f"{where}: Kontostand-Zeile weder Anfangs- noch Endsaldo")
