"""Exact decimals from German number texts ('2.003,25', '102,38333'); never float."""
from __future__ import annotations

import re
from decimal import Decimal

from .depot_errors import DepotFormatError


class GermanDecimal:
    _PATTERN = re.compile(r"^-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?$")

    @classmethod
    def parse(cls, text: str, what: str = "Zahl") -> Decimal:
        s = text.strip()
        if not cls._PATTERN.match(s):
            raise DepotFormatError(f"{what} {text!r}: keine deutsche Zahl (z. B. 1.234,56)")
        return Decimal(s.replace(".", "").replace(",", "."))

    @staticmethod
    def exact_text(value: Decimal) -> str:
        """canonical plain text without exponent or trailing zeros: 1.00 -> '1', 102.38333 -> '102.38333'"""
        return format(value.normalize(), "f")
