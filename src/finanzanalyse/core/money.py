"""Amounts as whole cents (int). Parses the German formats of the bank exports and statements:
'1.234,56', '-43,81', '62,63-', '3.512,11+', '0,00', '-10.995,59', '5', '1.234,56 EUR', '12,5 €'."""
from __future__ import annotations

import re

from .errors import MoneyParseError


class Money:
    # digits with optional thousands dots (groups of exactly three) or plain digits, then
    # an optional decimal comma with one or two digits
    _NUMBER = re.compile(r"^(?P<int>\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<frac>\d{1,2}))?$")
    _CURRENCY = re.compile(r"\s*(?:EUR|€)$", re.IGNORECASE)
    _MINUS = "-−–"  # hyphen, unicode minus, en dash

    @classmethod
    def parse_cents(cls, text: str) -> int:
        """'1.234,56' -> 123456, '62,63-' -> -6263; raises MoneyParseError on anything else
        (a decimal point like '12.34' is rejected, it is ambiguous in German exports)"""
        if not isinstance(text, str):
            raise MoneyParseError(f"Betrag {text!r}: kein Text")
        s = cls._CURRENCY.sub("", text.strip()).replace(" ", "").replace(" ", "")
        sign = 1
        lead, trail = s[:1], s[-1:]
        if lead and (lead in cls._MINUS or lead == "+"):
            sign = -1 if lead in cls._MINUS else 1
            s = s[1:]
            if s[-1:] and (s[-1:] in cls._MINUS or s[-1:] == "+"):
                raise MoneyParseError(f"Betrag {text!r}: Vorzeichen vorne und hinten")
        elif trail and (trail in cls._MINUS or trail == "+"):
            sign = -1 if trail in cls._MINUS else 1
            s = s[:-1]
        m = cls._NUMBER.match(s)
        if not m:
            raise MoneyParseError(f"Betrag {text!r}: kein deutsches Betragsformat (z. B. 1.234,56)")
        euros = int(m.group("int").replace(".", ""))
        frac = (m.group("frac") or "0").ljust(2, "0")
        return sign * (euros * 100 + int(frac))

    @staticmethod
    def format(cents: int, currency: str = "€") -> str:
        """123456 -> '1.234,56 €', -5 -> '-0,05 €'"""
        if isinstance(cents, bool) or not isinstance(cents, int):
            raise TypeError(f"cents must be int, got {cents!r}")
        sign = "-" if cents < 0 else ""
        euros, rest = divmod(abs(cents), 100)
        text = f"{sign}{euros:,}".replace(",", ".") + f",{rest:02d}"
        return f"{text} {currency}" if currency else text
