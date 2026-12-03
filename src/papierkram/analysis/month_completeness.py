"""Which calendar months the data of a set of bank accounts covers completely (docs/analysis.md,
"Kategoriebericht"): the month range from the first to the last day of their data, and per month
whether every account covers it - the month in which an account's data begins or ends (the first and
the current month) is never complete, a hole or 'debits only' in between makes a month incomplete. A closed
account counts only up to its closing day."""
from __future__ import annotations

import datetime as dt
from typing import Sequence

from .account_coverage import AccountCoverage
from .german_format import GermanFormat as G
from .position_period import PositionPeriod


class MonthCompleteness:
    def __init__(self, accounts: Sequence[AccountCoverage]):
        self.accounts = tuple(a for a in accounts if a.start and a.end)
        if not self.accounts:
            self.months: tuple[str, ...] = ()
            return
        first = PositionPeriod.month_of(min(a.start for a in self.accounts))
        last = PositionPeriod.month_of(max(a.end for a in self.accounts))
        months, month = [], first
        while month <= last:
            months.append(month)
            month = PositionPeriod.shift(month, 1)
        self.months = tuple(months)

    def complete(self, month: str) -> bool:
        return not self.reason(month)

    def reason(self, month: str) -> str:
        """'' for a complete month, else why not (German, short)"""
        first_day = dt.date.fromisoformat(month + "-01")
        last_day = PositionPeriod.month_end(month)
        for a in self.accounts:
            if a.start > first_day:
                return f"Daten erst ab {G.date(a.start.isoformat())}"
            if a.end < a.needed_until(last_day):
                return f"Daten nur bis {G.date(a.end.isoformat())}"
            if not PositionPeriod.covers(a, month):
                return f"Lücke in {a.label}"
        return ""

    def complete_months(self, months: Sequence[str] | None = None) -> list[str]:
        return [m for m in (self.months if months is None else months) if self.complete(m)]

    @property
    def last_complete(self) -> str | None:
        return next((m for m in reversed(self.months) if self.complete(m)), None)
