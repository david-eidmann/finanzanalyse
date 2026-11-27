"""German display formats for the report; None (unknown) becomes an en dash."""
from __future__ import annotations

from finanzanalyse.core.money import Money


class GermanFormat:
    UNKNOWN = "–"

    @classmethod
    def money(cls, cents: int | None) -> str:
        return cls.UNKNOWN if cents is None else Money.format(cents)

    @classmethod
    def date(cls, iso: str | None) -> str:
        """2026-11-27 -> 27.11.2026"""
        if iso is None:
            return cls.UNKNOWN
        year, month, day = iso[:10].split("-")
        return f"{day}.{month}.{year}"

    @classmethod
    def month(cls, iso: str | None) -> str:
        """2026-11 (or a full date) -> 11/2026"""
        if iso is None:
            return cls.UNKNOWN
        year, month = iso[:7].split("-")
        return f"{month}/{year}"

    @classmethod
    def percent(cls, share: float | None, decimals: int = 0) -> str:
        """0.123 -> '12 %'"""
        if share is None:
            return cls.UNKNOWN
        return cls.number(share * 100, decimals) + " %"

    @classmethod
    def number(cls, value: float | None, decimals: int = 1, signed: bool = False) -> str:
        if value is None:
            return cls.UNKNOWN
        return f"{value:{'+' if signed else ''}.{decimals}f}".replace(".", ",")

    @classmethod
    def timestamp(cls, iso: str) -> str:
        """2026-11-27T10:15:00 -> 27.11.2026 10:15"""
        return f"{cls.date(iso)} {iso[11:16]}".strip()
