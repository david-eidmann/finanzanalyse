"""A lasting change of the amount of a recurring payment (amounts as positive cents)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class PriceStep:
    date: dt.date                 # first booking at the new level
    booking_id: int               # that booking
    old_cents: int
    new_cents: int
    held_days: int | None = None  # how long the old level had held before (None: unknown, series began with it)

    @property
    def pct(self) -> float:
        """change in percent, positive = more expensive"""
        return (self.new_cents - self.old_cents) * 100.0 / self.old_cents

    @property
    def pct_per_year(self) -> float | None:
        """the change spread over the time the old price held (None if that is unknown or under 30 days)"""
        if not self.held_days or self.held_days < 30:
            return None
        return ((self.new_cents / self.old_cents) ** (365.0 / self.held_days) - 1) * 100.0
