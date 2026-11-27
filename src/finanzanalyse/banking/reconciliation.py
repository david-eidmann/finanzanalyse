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

    @property
    def failed(self) -> list[ReconciliationStep]:
        return [s for s in self.steps if not s.ok]

    @property
    def ok(self) -> bool:
        return not self.failed and not self.conflicts

    def to_dict(self) -> dict:
        return {"ok": self.ok, "checkpoints": self.checkpoints, "steps": [s.to_dict() for s in self.steps],
                "conflicts": self.conflicts, "opening_date": self.opening_date,
                "opening_balance": self.opening_balance, "unchecked_after": self.unchecked_after,
                "unchecked_bookings": self.unchecked_bookings}
