"""Builds invented bookings for the tests of the recurring-payment detector."""
from __future__ import annotations

import calendar
import datetime as dt
import itertools
from typing import Sequence

from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.counterparty import Counterparty


class SeriesFactory:
    ACCOUNT = 1

    def __init__(self):
        self._ids = itertools.count(1)

    @staticmethod
    def add_months(day: dt.date, months: int) -> dt.date:
        index = day.year * 12 + day.month - 1 + months
        year, month = divmod(index, 12)
        return dt.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))

    def booking(self, day: dt.date, cents: int, mandate: str | None = None, account_id: int = ACCOUNT) -> Booking:
        """cents < 0 is a debit"""
        return Booking(id=next(self._ids), account_id=account_id, account_kind="giro", booking_date=day,
                       amount_cents=cents, mandate_reference=mandate)

    @staticmethod
    def counterparty(key: str) -> Counterparty:
        return Counterparty(key=key, name=key.split(":", 1)[-1].title(), basis="name")

    def entries(self, key: str, bookings: Sequence[Booking]) -> list[tuple[Booking, Counterparty]]:
        counterparty = self.counterparty(key)
        return [(b, counterparty) for b in bookings]

    def periodic(self, first: dt.date, count: int, cents: int | Sequence[int], months: int = 1,
                 offsets: Sequence[int] = (0,), skip: Sequence[int] = (), mandate: str | None = None) -> list[Booking]:
        """count payments every 'months' from 'first' (day clamped to the month's end), shifted by the
        cyclic offsets in days; slot numbers in 'skip' are left out; cents per payment or one for all"""
        result = []
        for i in range(count):
            if i in skip:
                continue
            day = self.add_months(first, i * months) + dt.timedelta(days=offsets[i % len(offsets)])
            amount = cents if isinstance(cents, int) else cents[i]
            result.append(self.booking(day, amount, mandate))
        return result
