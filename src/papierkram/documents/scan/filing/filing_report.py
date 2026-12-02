"""The report of one filing stage ('kopf', 'ablegen', 'bereich') inside the run report: numbers by German
label, named items (document reference + what happened) and the cost of its calls. lines(): plain German."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from ...intake.cost_estimate import CostEstimate


class FilingReport:
    TITLES = {"kopf": "Dokumentköpfe", "ablegen": "Ablage ins Archiv", "bereich": "Bereiche (Trennzettel)"}
    REMOVED = "von Gunnar entfernt"     # every stage's count of the documents Gunnar took out of the archive

    def __init__(self, name: str):
        self.name = name
        self.counts: Counter = Counter()
        self.items: list[tuple[str, str]] = []      # (D12, what)
        self.usd = Decimal(0)
        self.stopped: str | None = None
        self.failed = False

    def count(self, label: str, ref: str | None = None, what: str = "") -> None:
        self.counts[label] += 1
        if ref is not None and what:
            self.items.append((ref, what))

    def lines(self) -> list[str]:
        title = self.TITLES.get(self.name, self.name)
        numbers = ", ".join(f"{k} {n}" for k, n in self.counts.items() if n) or "nichts zu tun"
        lines = [f"{title}: {numbers}" + (f" ({CostEstimate.text(self.usd)})" if self.usd else "")]
        lines += [f"  {ref}: {what}" for ref, what in self.items]
        if self.stopped:
            lines.append(f"  angehalten: {self.stopped}")
        return lines

    def to_dict(self) -> dict:
        return {"zahlen": dict(self.counts), "dokumente": [{"dokument": r, "was": w} for r, w in self.items],
                "kosten_usd": str(self.usd), "angehalten": self.stopped}
