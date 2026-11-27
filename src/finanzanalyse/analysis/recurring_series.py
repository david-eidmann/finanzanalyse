"""A series of payments to (or from) one counterparty, as found by RecurringDetector.
Amounts are positive cents whatever the direction."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .booking import Booking
from .counterparty import Counterparty
from .price_step import PriceStep


@dataclass(frozen=True)
class RecurringSeries:
    key: str                               # stable: '<counterparty key>|<direction>|<interval>|<discriminator>'
    counterparty: Counterparty
    direction: str                         # debit | credit
    interval_months: int                   # 1, 2, 3, 6, 12; 0 = irregular (habitual, no period)
    bookings: tuple[Booking, ...]          # the members, oldest first
    typical_cents: int                     # current amount per payment (level of the latest payments)
    amount_kind: str                       # fixed | stepped | variable
    annual_cents: int                      # what it costs (or brings) per year at the current level
    first_seen: dt.date
    last_seen: dt.date
    next_expected: dt.date | None          # None: irregular or ended
    status: str                            # active | new | overdue | ended
    price_steps: tuple[PriceStep, ...] = ()
    double_payments: tuple[tuple[int, int], ...] = ()   # pairs of booking ids in the same period
    skipped: tuple[dt.date, ...] = ()      # expected dates inside the series without a payment
    confidence: float = 1.0                # 0..1: how sure the detector is that this is a series

    INTERVAL_LABELS = {0: "unregelmäßig", 1: "monatlich", 2: "zweimonatlich", 3: "vierteljährlich",
                       6: "halbjährlich", 12: "jährlich"}
    STATUS_LABELS = {"active": "läuft", "new": "neu", "overdue": "überfällig", "ended": "beendet"}

    @property
    def interval_label(self) -> str:
        return self.INTERVAL_LABELS[self.interval_months]

    @property
    def status_label(self) -> str:
        return self.STATUS_LABELS[self.status]

    @property
    def is_periodic(self) -> bool:
        return self.interval_months > 0

    @property
    def booking_ids(self) -> tuple[int, ...]:
        return tuple(b.id for b in self.bookings)
