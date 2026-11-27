"""Everything one analysis pass knows, built once by AnalysisService and read by the findings,
the financial position, the insurance overview, the Fehlliste provider and the report."""
from __future__ import annotations

import datetime as dt
from collections import Counter
from dataclasses import dataclass, field
from typing import Mapping

from .account_coverage import AccountCoverage
from .assignment import Assignment
from .booking import Booking
from .category import Category
from .counterparty import Counterparty
from .loan_instalment import LoanInstalment
from .recurring_series import RecurringSeries


@dataclass(frozen=True)
class AnalysisRun:
    today: dt.date
    bookings: tuple[Booking, ...]                    # all accounts, oldest first
    coverage: tuple[AccountCoverage, ...]            # bank accounts (no depots)
    counterparties: Mapping[int, Counterparty]       # booking id -> counterparty
    assignments: Mapping[int, Assignment]            # booking id -> effective category (every booking)
    series: tuple[RecurringSeries, ...]              # by annual_cents descending
    akte_links: Mapping[int, str] = field(default_factory=dict)   # booking id -> akte_key (not rejected)
    loan_instalments: tuple[LoanInstalment, ...] = ()

    def category(self, booking: Booking) -> Category:
        return self.assignments[booking.id].category

    def counterparty(self, booking: Booking) -> Counterparty:
        return self.counterparties[booking.id]

    def series_category(self, series: RecurringSeries) -> Category:
        """the category most of the series' bookings carry (the latest booking breaks a tie)"""
        counts = Counter(self.category(b).path for b in series.bookings)
        best = max(counts.values())
        for booking in reversed(series.bookings):
            category = self.category(booking)
            if counts[category.path] == best:
                return category
        raise ValueError(f"series {series.key} has no bookings")

    def series_akte(self, series: RecurringSeries) -> str | None:
        """the Akte most of the series' bookings are linked to, None without a link"""
        counts = Counter(self.akte_links[b.id] for b in series.bookings if b.id in self.akte_links)
        return min(counts, key=lambda key: (-counts[key], key)) if counts else None

    def account(self, account_id: int) -> AccountCoverage:
        for coverage in self.coverage:
            if coverage.account_id == account_id:
                return coverage
        raise KeyError(f"account {account_id} has no coverage (a depot?)")

    @property
    def horizon(self) -> dt.date:
        """the last day any account's data reaches; today when there is no data"""
        return max((c.end for c in self.coverage if c.end), default=self.today)

    def bookings_by_id(self) -> dict[int, Booking]:
        return {b.id: b for b in self.bookings}
