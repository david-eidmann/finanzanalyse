"""The depot as of the latest export of each depot (docs/depot.md): value, largest position and its
share, shares by security class. The class is the 'Gattung' of the export: an 'ETF' can be narrow
(one sector, one country), so the class shares do not prove diversification - the note says so."""
from __future__ import annotations

from collections import Counter

from ..depot.repository import DepotRepository
from .german_format import GermanFormat


class DepotSummary:
    CLASS_LABELS = {"ETF": "ETFs", "Aktie": "Einzelaktien"}
    OTHER_LABEL = "Sonstige (Zertifikate, Rohstoffe …)"

    def __init__(self, repository: DepotRepository):
        self.positions: list[dict] = []
        self.dates: list[str] = []
        for depot in repository.depots():
            snapshots = repository.latest_snapshots(depot["id"], 1)
            if not snapshots:
                continue
            self.dates.append(snapshots[0]["exported_at"][:10])
            for p in repository.positions(snapshots[0]["id"]):
                self.positions.append({"name": p["name"], "kind": p["kind"] or "", "value_cents": p["value_cents"]})
        self.positions.sort(key=lambda p: (-p["value_cents"], p["name"]))

    @property
    def value_cents(self) -> int:
        return sum(p["value_cents"] for p in self.positions)

    @property
    def date(self) -> str | None:
        """the oldest of the latest export dates (when there are several depots)"""
        return min(self.dates) if self.dates else None

    def share(self, cents: int) -> float:
        return cents / self.value_cents if self.value_cents > 0 else 0.0

    def class_shares(self) -> list[tuple[str, float]]:
        totals: Counter = Counter()
        for p in self.positions:
            totals[self.CLASS_LABELS.get(p["kind"], self.OTHER_LABEL)] += p["value_cents"]
        return sorted(((label, self.share(cents)) for label, cents in totals.items()), key=lambda t: (-t[1], t[0]))

    @property
    def note(self) -> str:
        return (f"Kurswerte aus der Depotübersicht vom {GermanFormat.date(self.date)}. Die Klasse ist die Gattung "
                "laut Export: 'ETF' sagt nichts darüber, wie breit gestreut ein Fonds ist (ein Branchen- oder "
                "Länder-ETF ist es nicht).")

    def to_dict(self) -> dict | None:
        if not self.positions:
            return None
        largest = self.positions[0]
        return {"value_cents": self.value_cents, "date": self.date, "largest_name": largest["name"],
                "largest_share": round(self.share(largest["value_cents"]), 4),
                "shares": [{"label": label, "share": round(share, 4)} for label, share in self.class_shares()],
                "positions": [{**p, "share": round(self.share(p["value_cents"]), 4)} for p in self.positions],
                "note": self.note}
