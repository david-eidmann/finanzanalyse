"""Who receives the money of a category: per counterparty net sum (refunds deducted), number of
payments, average payment, first and last day - the largest first, the rest as one line."""
from __future__ import annotations

from typing import Sequence

from .analysis_run import AnalysisRun
from .booking import Booking


class CategoryCounterparties:
    TOP = 15

    def __init__(self, run: AnalysisRun, bookings: Sequence[Booking]):
        self.run = run
        self.groups: dict[str, list[Booking]] = {}
        for b in bookings:
            self.groups.setdefault(run.counterparty(b).key, []).append(b)

    def build(self) -> dict:
        items = sorted((self._item(key, bookings) for key, bookings in self.groups.items()),
                       key=lambda i: (-i["total_cents"], i["name"]))
        top, rest = items[:self.TOP], items[self.TOP:]
        return {"items": top, "total_cents": sum(i["total_cents"] for i in items),
                "rest": {"counterparties": len(rest), "total_cents": sum(i["total_cents"] for i in rest),
                         "payments": sum(i["payments"] for i in rest)}}

    def _item(self, key: str, bookings: list[Booking]) -> dict:
        cp = self.run.counterparty(bookings[0])
        debits = [-b.amount_cents for b in bookings if b.is_debit]
        days = [b.booking_date for b in bookings]
        return {"key": key, "name": cp.name, "via": cp.via, "resolved": cp.resolved,
                "total_cents": -sum(b.amount_cents for b in bookings), "payments": len(debits),
                "refunds": len(bookings) - len(debits),
                "average_cents": round(sum(debits) / len(debits)) if debits else None,
                "first": min(days).isoformat(), "last": max(days).isoformat()}
