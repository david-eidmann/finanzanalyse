"""Everything one PDF statement says, independent of its layout: account, statement number,
period, opening and closing balance, bookings."""
from __future__ import annotations

import dataclasses
import datetime

from .statement_balance import StatementBalance
from .statement_booking import StatementBooking


@dataclasses.dataclass(frozen=True)
class Statement:
    layout: str                         # 'A', 'B' (giro statements), 'C' (loan annual statement)
    kind: str                           # account.kind: 'giro' or 'loan'
    kind_is_certain: bool               # False: 'Kontoauszug' says nothing about the kind, 'giro' is the default
    account_number: str                 # without leading zeros
    iban: str
    year: int                           # statement year
    number: int | None                  # statement number in the year; None for an annual statement
    period_start: datetime.date         # first day the statement covers
    period_end: datetime.date           # last day the statement covers
    opening: StatementBalance
    closing: StatementBalance
    bookings: tuple[StatementBooking, ...]

    @property
    def label(self) -> str:
        """'Auszug 8/2020' or 'Jahresauszug 2024'"""
        return f"Auszug {self.number}/{self.year}" if self.number is not None else f"Jahresauszug {self.year}"

    def booked_cents(self) -> int:
        return sum(b.amount_cents for b in self.bookings)
