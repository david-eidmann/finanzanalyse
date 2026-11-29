"""The money that went into a set of categories, per month and part (docs/analysis.md, "Kategoriebericht").

Amounts are net spending in positive cents: debits count positive, refunds and credits in the same
categories reduce the sum (a month can be negative). With debits_only, credits are left out (used for
the 'unklar' category, which counts by sign like in the financial position)."""
from __future__ import annotations

from collections import Counter
from typing import Callable, Iterable

from .analysis_run import AnalysisRun
from .booking import Booking
from .category import Category


class CategorySpending:
    def __init__(self, run: AnalysisRun, selects: Callable[[Category], bool], part_of: Callable[[Category], str],
                 debits_only: bool = False):
        self.run = run
        self.bookings: list[Booking] = []
        self.parts: dict[int, str] = {}                       # booking id -> part
        self.by_month: dict[str, Counter] = {}                # 'YYYY-MM' -> part -> net cents
        for booking in run.bookings:
            category = run.category(booking)
            if not selects(category) or (debits_only and not booking.is_debit):
                continue
            part = part_of(category)
            self.bookings.append(booking)
            self.parts[booking.id] = part
            self.by_month.setdefault(booking.month, Counter())[part] += -booking.amount_cents

    def part(self, booking: Booking) -> str:
        return self.parts[booking.id]

    def month_parts(self, month: str) -> Counter:
        return self.by_month.get(month, Counter())

    def total(self, months: Iterable[str]) -> int:
        return sum(sum(self.month_parts(m).values()) for m in months)

    def part_totals(self, months: Iterable[str]) -> Counter:
        result: Counter = Counter()
        for m in months:
            result.update(self.month_parts(m))
        return result

    def in_months(self, months: Iterable[str]) -> list[Booking]:
        wanted = set(months)
        return [b for b in self.bookings if b.month in wanted]
