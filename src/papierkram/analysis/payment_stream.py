"""The bookings of one counterparty in one direction (debit or credit), possibly narrowed to one
SEPA mandate: the input in which RecurringDetector looks for series."""
from __future__ import annotations

from dataclasses import dataclass

from .booking import Booking
from .counterparty import Counterparty


@dataclass(frozen=True)
class PaymentStream:
    counterparty: Counterparty
    direction: str                       # debit | credit
    bookings: tuple[Booking, ...]        # oldest first, ties by id
    mandate: str | None = None           # set when the counterparty's bookings were split by mandate

    @property
    def key_prefix(self) -> str:
        return f"{self.counterparty.key}|{self.direction}"
