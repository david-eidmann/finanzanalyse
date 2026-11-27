"""The bookings of one stream that fit a period and phase: one primary payment per filled slot plus
extra payments of the same amount in a filled slot (double payments)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .booking import Booking
from .interval import Interval


@dataclass(frozen=True)
class PhaseFit:
    interval: Interval
    anchor: dt.date                                  # slot 0; slot k is anchor + k periods
    primaries: tuple[tuple[int, Booking, int], ...]  # (slot, booking, offset days), by slot
    doubles: tuple[tuple[Booking, Booking], ...] = ()  # (primary, extra payment in the same slot)
    mode: str = "phase"                              # phase: any amount | level: amount-led (mixed streams)

    def __post_init__(self):
        if not self.primaries:
            raise ValueError(f"PhaseFit ohne Zahlungen ({self.interval.months} Monate, {self.anchor})")

    @property
    def hits(self) -> int:
        return len(self.primaries)

    @property
    def first_slot(self) -> int:
        return self.primaries[0][0]

    @property
    def last_slot(self) -> int:
        return self.primaries[-1][0]

    @property
    def slots(self) -> int:
        return self.last_slot - self.first_slot + 1

    @property
    def coverage(self) -> float:
        return self.hits / self.slots

    @property
    def regularity(self) -> float:
        """1 = every payment on the expected day, 0 = all at the edge of the tolerance"""
        mean = sum(abs(offset) for _, _, offset in self.primaries) / self.hits
        return max(0.0, 1.0 - mean / self.interval.tolerance_days)

    @property
    def primary_bookings(self) -> tuple[Booking, ...]:
        return tuple(b for _, b, _ in self.primaries)

    @property
    def members(self) -> tuple[Booking, ...]:
        """primaries and double payments, oldest first"""
        extra = tuple(extra for _, extra in self.doubles)
        return tuple(sorted(self.primary_bookings + extra, key=lambda b: (b.booking_date, b.id)))

    @property
    def skipped(self) -> tuple[dt.date, ...]:
        filled = {k for k, _, _ in self.primaries}
        return tuple(self.slot_date(k) for k in range(self.first_slot, self.last_slot + 1) if k not in filled)

    def slot_date(self, k: int) -> dt.date:
        return self.interval.slot_date(self.anchor, k)

    @property
    def next_expected(self) -> dt.date:
        return self.slot_date(self.last_slot + 1)
