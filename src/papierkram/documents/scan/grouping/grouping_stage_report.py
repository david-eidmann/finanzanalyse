"""What the stage 'ordnen' of 'scan lauf' did: the calls (paid / from the cache, cost), the accounting
summary of the new plan, pages left out (not read yet, blocked feeds) and why it stopped early. With a batch
gate: the calls queued for the batch (with their estimate at the batch price) and those waiting in an open batch
(line 'Batch: ...', JSON 'batch' - only when there were any)."""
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
        if g.settled_pages:
            lines.append(f"{g.settled_pages} unklare Seite(n)/Dublette(n) ohne neuen Anlass nicht neu gefragt "
                         "(Entscheidung bleibt)")
        if g.pseudonymised_calls:
            lines.append(f"Pseudonymisiert: {g.pseudonymised_calls} Textaufruf(e) mit zusammen {g.replacements} "
                         "Ersetzung(en)")
        if g.batch_queued or g.batch_waiting:
            lines.append(f"Batch: {g.batch_queued} Aufruf(e) eingereicht (geschätzt "
                         f"{CostEstimate.text(g.batch_queued_usd)}), {g.batch_waiting} wartend in einem "
                         "offenen Batch")
        lines += [f"Hinweis: {n}" for n in g.notices()]
        if self.summary is not None:
            s = self.summary
            lines.append(f"Dokumente {s.documents} ({s.document_pages} Seiten), unklar {s.unclear}, Dubletten "
                         f"{s.duplicates}, fehlende Seiten {s.missing_pages}, leer {s.empty}, Sichtschutz {s.privacy}, "
                         f"Trenner {s.separators}, ohne Bereich {s.open_documents}"
                         + (f", von Gunnar entfernt {s.removed_documents} ({s.removed_pages} Seiten)"
                            if s.removed_documents else ""))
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
        data = {"aufrufe_bezahlt": g.paid_calls, "aus_zwischenspeicher": g.cache_hits, "usd": str(g.usd),
                "unbrauchbar": len(g.failures), "unveraendert_nicht_gefragt": g.settled_pages,
                "pseudonymisiert": {"aufrufe": g.pseudonymised_calls, "ersetzungen": g.replacements},
                "hinweise": g.notices(), "stand": self.summary.to_dict() if self.summary else None,
                "ungelesen": self.unread, "gesperrt": self.blocked, "angehalten": self.stopped,
                "aufrufe": g.calls}
        if g.batch_queued or g.batch_waiting:
            data["batch"] = {"eingereicht": g.batch_queued, "geschaetzt_usd": str(g.batch_queued_usd),
                             "wartet": g.batch_waiting}
        return data
