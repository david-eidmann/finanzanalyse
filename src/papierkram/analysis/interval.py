"""The period of a recurring payment and every rule that depends on it: the date tolerance around the
expected day, how many slots may be missing in a row, the minimum evidence and when a series ends."""
from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from functools import lru_cache

AVERAGE_MONTH_DAYS = 30.44


@dataclass(frozen=True)
class Interval:
    MIN_MONTH_DAYS = 28         # no month is shorter, also with the day clamped to the month's end

    months: int                 # 1, 2, 3, 6, 12
    tolerance_days: int         # a payment this far from the expected date still belongs to the slot
    max_gap: int                # missing slots in a row that do not break the series
    min_payments: int           # fewer payments are never reported
    full_evidence: int          # from this many payments on, the count no longer limits the confidence
    ended_after_days: int | None = None   # overdue this long = ended; None: one full interval

    @staticmethod
    def all() -> tuple[Interval, ...]:
        return _ALL

    def slot_date(self, anchor: dt.date, k: int) -> dt.date:
        """expected date of slot k: the anchor moved by k periods, the day clamped to the month's end"""
        return _add_months(anchor, k * self.months)

    def nearest_slot(self, anchor: dt.date, day: dt.date) -> tuple[int, int]:
        """(slot index, offset in days of 'day' against that slot's expected date)"""
        months = (day.year - anchor.year) * 12 + day.month - anchor.month + (day.day - anchor.day) / AVERAGE_MONTH_DAYS
        guess = round(months / self.months)
        month, ordinal = anchor.year * 12 + anchor.month - 1, day.toordinal()
        best = None
        for k in (guess - 1, guess, guess + 1):
            offset = ordinal - _day_ordinal(month + k * self.months, anchor.day)
            if best is None or abs(offset) < abs(best[1]):
                best = (k, offset)
        return best

    def slot_table(self, anchor: dt.date, first: dt.date, last: dt.date) -> tuple[int, list[int]]:
        """(index of the first slot, expected days as ordinals) for every slot that can be nearest to a
        day between first and last - and one or two more on each side"""
        month = anchor.year * 12 + anchor.month - 1
        k_first = ((first.year * 12 + first.month - 1) - month) // self.months - 2
        k_last = -(-((last.year * 12 + last.month - 1) - month) // self.months) + 2
        return k_first, [_day_ordinal(month + k * self.months, anchor.day) for k in range(k_first, k_last + 1)]

    def max_slots(self, span_days: int) -> int:
        """an upper bound of the slots (of any phase) whose payments can lie within span_days:
        consecutive expected dates are at least 28 days per month apart"""
        return (span_days + 2 * self.tolerance_days) // (self.MIN_MONTH_DAYS * self.months) + 1

    def is_ended(self, next_expected: dt.date, horizon: dt.date) -> bool:
        if self.ended_after_days is not None:
            return (horizon - next_expected).days > self.ended_after_days
        return horizon > _add_months(next_expected, self.months)

    def is_overdue(self, next_expected: dt.date, horizon: dt.date) -> bool:
        return (horizon - next_expected).days > self.tolerance_days


@lru_cache(maxsize=65536)
def _add_months(day: dt.date, months: int) -> dt.date:
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


@lru_cache(maxsize=65536)
def _day_ordinal(month_index: int, day: int) -> int:
    """ordinal of the day in month 'month_index' (year * 12 + month - 1), clamped to the month's end"""
    year, month = divmod(month_index, 12)
    return dt.date(year, month + 1, min(day, calendar.monthrange(year, month + 1)[1])).toordinal()


_ALL = (
    Interval(1, tolerance_days=6, max_gap=2, min_payments=3, full_evidence=8),
    Interval(2, tolerance_days=9, max_gap=1, min_payments=3, full_evidence=6),
    Interval(3, tolerance_days=12, max_gap=1, min_payments=3, full_evidence=5),
    Interval(6, tolerance_days=18, max_gap=1, min_payments=3, full_evidence=4),
    Interval(12, tolerance_days=25, max_gap=1, min_payments=2, full_evidence=4, ended_after_days=60),
)
