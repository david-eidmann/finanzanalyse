"""Result of the balance reconciliation of one account."""
from __future__ import annotations

import dataclasses

from .reconciliation_step import ReconciliationStep


@dataclasses.dataclass
class Reconciliation:
    steps: list[ReconciliationStep] = dataclasses.field(default_factory=list)
    conflicts: list[dict] = dataclasses.field(default_factory=list)   # one day, differing balances
    checkpoints: int = 0
    opening_date: str | None = None       # first booking day before the first known balance
    opening_balance: int | None = None    # balance implied for the start of that day
    unchecked_after: str | None = None    # bookings after the last known balance: last such day
    unchecked_bookings: int = 0
    unchecked_until: str | None = None    # bookings up to the first known balance: that day
    unchecked_before: int = 0
    total_bookings: int = 0

    OK, DEVIATION, UNCHECKED = "ok", "deviation", "unchecked"

    @property
    def failed(self) -> list[ReconciliationStep]:
        return [s for s in self.steps if not s.ok]

    @property
    def deviates(self) -> bool:
        return bool(self.failed or self.conflicts)

    @property
    def state(self) -> str:
        """'ok' only if at least one section was checked and all agree; without two known balances
        nothing was checked ('unchecked') - that is not a result, and must not read like one"""
        if self.deviates:
            return self.DEVIATION
        return self.OK if self.steps else self.UNCHECKED

    @property
    def ok(self) -> bool:
        return self.state == self.OK

    @property
    def checked_bookings(self) -> int:
        """bookings inside the checked sections"""
        return sum(s.bookings for s in self.steps)

    def to_dict(self) -> dict:
        return {"state": self.state, "ok": self.ok, "checkpoints": self.checkpoints,
                "steps": [s.to_dict() for s in self.steps],
                "conflicts": self.conflicts, "opening_date": self.opening_date,
                "opening_balance": self.opening_balance, "unchecked_after": self.unchecked_after,
                "unchecked_bookings": self.unchecked_bookings, "unchecked_until": self.unchecked_until,
                "unchecked_before": self.unchecked_before, "checked_bookings": self.checked_bookings,
                "total_bookings": self.total_bookings}
