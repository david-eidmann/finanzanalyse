"""The period of the financial position: the last (up to) 12 full calendar months that every giro
account covers completely (docs/analysis.md, "Finanzlage"), and which months the other accounts cover."""
from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

from .account_coverage import AccountCoverage
from .german_format import GermanFormat


@dataclass(frozen=True)
class PositionPeriod:
    months: tuple[str, ...]            # 'YYYY-MM', oldest first; empty: no giro month is complete
    reason: str = ""                   # why the period is shorter than 12 months (German), '' if it is not

    LENGTH = 12
    TOLERANCE_DAYS = 3                 # a statement may start or end on a working day near the month boundary

    @classmethod
    def from_coverage(cls, coverage: tuple[AccountCoverage, ...], horizon: dt.date) -> "PositionPeriod":
        giros = [c for c in coverage if c.kind == "giro"]
        if not giros:
            return cls((), "kein Girokonto in den Daten")
        starts = [c.start for c in giros if c.start]
        earliest = cls.month_of(min(starts)) if starts else cls.month_of(horizon)
        month = cls.month_of(horizon)
        common: list[str] = []
        while len(common) < cls.LENGTH and month >= earliest:
            if all(cls.covers(c, month) for c in giros):
                common.append(month)
            elif common:
                break
            month = cls.shift(month, -1)
        months = tuple(reversed(common))
        if not months:
            return cls((), "kein Monat, in dem jedes Girokonto vollständig vorliegt")
        if len(months) < cls.LENGTH:
            starts = ", ".join(f"{c.label} ab {GermanFormat.date(c.complete_from.isoformat())}"
                               for c in giros if c.complete_from)
            return cls(months, f"nur {len(months)} volle Monate mit vollständigen Girodaten ({starts})")
        return cls(months)

    # --- months ------------------------------------------------------------------------
    @property
    def first_day(self) -> dt.date | None:
        return dt.date.fromisoformat(self.months[0] + "-01") if self.months else None

    @property
    def last_day(self) -> dt.date | None:
        return self.month_end(self.months[-1]) if self.months else None

    @property
    def text(self) -> str:
        if not self.months:
            return "kein Zeitraum"
        return (f"{GermanFormat.month(self.months[0])} - {GermanFormat.month(self.months[-1])} "
                f"({len(self.months)} Monate)")

    def missing_months(self, coverage: AccountCoverage) -> list[str]:
        """the period's months this account does not cover completely"""
        return [m for m in self.months if not self.covers(coverage, m)]

    @classmethod
    def covers(cls, coverage: AccountCoverage, month: str) -> bool:
        """True if the complete spans of the account cover the month, give or take a few days at its edges;
        a closed account needs them only up to its closing day"""
        first = dt.date.fromisoformat(month + "-01") + dt.timedelta(days=cls.TOLERANCE_DAYS)
        last = coverage.needed_until(cls.month_end(month) - dt.timedelta(days=cls.TOLERANCE_DAYS))
        if last < first:
            return True
        day = first
        for a, b in sorted(coverage.complete):
            if a > day:
                return False
            if b >= day:
                day = b + dt.timedelta(days=1)
            if day > last:
                return True
        return day > last

    @staticmethod
    def month_of(day: dt.date) -> str:
        return day.strftime("%Y-%m")

    @staticmethod
    def month_end(month: str) -> dt.date:
        year, mon = int(month[:4]), int(month[5:7])
        return dt.date(year, mon, calendar.monthrange(year, mon)[1])

    @staticmethod
    def shift(month: str, months: int) -> str:
        index = int(month[:4]) * 12 + int(month[5:7]) - 1 + months
        year, mon = divmod(index, 12)
        return f"{year:04d}-{mon + 1:02d}"

    @classmethod
    def months_text(cls, months: list[str]) -> str:
        """'12/2025, 01/2026' - at most four named, then a count"""
        named = ", ".join(GermanFormat.month(m) for m in months[:4])
        return named if len(months) <= 4 else f"{named} und {len(months) - 4} weitere"
