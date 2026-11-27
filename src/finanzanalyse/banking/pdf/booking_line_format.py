"""The booking line of the newer layouts (giro from 11/2021, loan annual statement): date and
booking text run together, the value date follows only when it differs, the amount has a leading
minus: '02.06.2025Basislastschrift  -43,81', '29.02.2024Darlehenszins / Wert: 30.02.2024  -22,46'."""
from __future__ import annotations

import re


class BookingLineFormat:
    DATE = r"\d{2}\.\d{2}\.\d{4}"
    AMOUNT = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$")
    FIRST_LINE = re.compile(rf"^({DATE}) ?(.*?)(?:\s*/\s*Wert:\s*(\S+))?$")

    @classmethod
    def split(cls, text: str) -> tuple[str, str, str | None] | None:
        """(booking date, booking text, value date or None) - None if the text is no booking line"""
        m = cls.FIRST_LINE.match(text)
        if not m or not m.group(2).strip():
            return None
        return m.group(1), m.group(2).strip(), m.group(3)
