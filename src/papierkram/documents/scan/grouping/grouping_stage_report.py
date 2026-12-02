"""What the stage 'ordnen' of 'scan lauf' did: the calls (paid / from the cache, cost), the accounting
summary of the new plan, pages left out (not read yet, blocked feeds) and why it stopped early."""
from __future__ import annotations

from dataclasses import dataclass

from ...intake.cost_estimate import CostEstimate
from .accounting_summary import AccountingSummary
from .grouping_report import GroupingReport


@dataclass
class GroupingStageReport:
    grouping: GroupingReport
    summary: AccountingSummary | None = None        # None: the plan was not rewritten (stopped)
    unread: int = 0
    blocked: int = 0
    stopped: str | None = None

    def lines(self) -> list[str]:
        g = self.grouping
        lines = [f"Ordnung: {g.paid_calls} Aufruf(e) bezahlt ({CostEstimate.text(g.usd)}), {g.cache_hits} aus dem "
                 f"Zwischenspeicher, {len(g.failures)} unbrauchbare Antwort(en)"]
        if self.summary is not None:
            s = self.summary
            lines.append(f"Dokumente {s.documents} ({s.document_pages} Seiten), unklar {s.unclear}, Dubletten "
                         f"{s.duplicates}, fehlende Seiten {s.missing_pages}, leer {s.empty}, Sichtschutz {s.privacy}, "
                         f"Trenner {s.separators}, ohne Bereich {s.open_documents}")
        if self.unread:
            lines.append(f"{self.unread} Seite(n) noch nicht gelesen - nicht geordnet, zählen als unklar; ein neuer "
                         "Lauf liest und ordnet sie")
        if self.blocked:
            lines.append(f"{self.blocked} Seite(n) aus gesperrten PDFs - nicht an die API, werden lokal abgelegt")
        if self.stopped:
            lines.append(f"Angehalten: {self.stopped}")
        lines += [f"  {line}" for line in g.lines() if "FEHLER" in line]
        return lines

    def to_dict(self) -> dict:
        g = self.grouping
        return {"aufrufe_bezahlt": g.paid_calls, "aus_zwischenspeicher": g.cache_hits, "usd": str(g.usd),
                "unbrauchbar": len(g.failures), "stand": self.summary.to_dict() if self.summary else None,
                "ungelesen": self.unread, "gesperrt": self.blocked, "angehalten": self.stopped,
                "aufrufe": g.calls}
