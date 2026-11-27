"""Zahlweise: the German words of akte.toml <-> months (1, 2, 3, 6, 12) as in the DB."""
from __future__ import annotations


class PaymentInterval:
    BY_NAME = {
        "monatlich": 1,
        "zweimonatlich": 2,
        "vierteljährlich": 3,
        "halbjährlich": 6,
        "jährlich": 12,
    }
    BY_MONTHS = {v: k for k, v in BY_NAME.items()}

    @classmethod
    def months(cls, name: str) -> int:
        try:
            return cls.BY_NAME[name.strip().lower()]
        except KeyError:
            raise ValueError(f"{name!r} ist keine Zahlweise ({', '.join(cls.BY_NAME)})") from None

    @classmethod
    def name(cls, months: int | None) -> str:
        return cls.BY_MONTHS.get(months, "") if months else ""
