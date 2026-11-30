"""One section of the balance reconciliation: from one known balance to the next."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class ReconciliationStep:
    date_from: str
    date_to: str
    balance_from: int
    balance_to: int
    booked: int            # sum of the bookings after date_from up to and including date_to
    bookings: int          # how many

    @property
    def expected(self) -> int:
        return self.balance_to - self.balance_from

    @property
    def difference(self) -> int:
        return self.booked - self.expected

    @property
    def ok(self) -> bool:
        return self.difference == 0

    def to_dict(self) -> dict:
        return {**dataclasses.asdict(self), "expected": self.expected, "difference": self.difference, "ok": self.ok}
