"""German dates of the bank files: 'dd.mm.yy' and 'dd.mm.yyyy'."""
from __future__ import annotations

import datetime
import re

from .bank_file_error import BankFileError


class GermanDate:
    _PATTERN = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})$")

    @classmethod
    def parse(cls, text: str, where: str) -> datetime.date:
        """a valid date or BankFileError naming `where` (e.g. 'Zeile 12, Buchungstag')"""
        value, invalid = cls.parse_lenient(text)
        if value is None:
            raise BankFileError(f"{where}: {text!r} ist kein gültiges Datum (TT.MM.JJ oder TT.MM.JJJJ)")
        return value

    @classmethod
    def parse_lenient(cls, text: str) -> tuple[datetime.date | None, str | None]:
        """(date, None) for a valid date, (None, text) for a date-shaped text that is no date
        ('30.02.26' - banks count interest months with 30 days), (None, None) for an empty text;
        anything else is not date-shaped and returns (None, text) as well"""
        s = (text or "").strip()
        if not s:
            return None, None
        m = cls._PATTERN.match(s)
        if not m:
            return None, s
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            return datetime.date(year, month, day), None
        except ValueError:
            return None, s
