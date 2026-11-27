"""The findings part of the report: every finding with its first evidence bookings (docs/analysis.md,
"Bericht"). The order is the engine's: ranked, decided ones last."""
from __future__ import annotations

from .analysis_run import AnalysisRun
from .booking import Booking
from .finding import Finding


class ReportFindings:
    EVIDENCE_SHOWN = 8

    def __init__(self, run: AnalysisRun, findings: list[Finding]):
        self.run, self.findings = run, findings
        self._bookings = run.bookings_by_id()

    def items(self) -> list[dict]:
        return [self._finding(f) for f in self.findings]

    def _finding(self, f: Finding) -> dict:
        evidence = [self._bookings[i] for i in f.booking_ids if i in self._bookings]
        return {"key": f.key, "kind": f.kind, "kind_label": f.kind_label, "title": f.title, "detail": f.detail,
                "annual_effect_cents": f.annual_effect_cents, "confidence": round(f.confidence, 2),
                "score": round(f.score), "action": f.action, "counterparty": f.counterparty,
                "akte_key": f.akte_key, "decision": f.decision, "evidence_total": len(f.booking_ids),
                "evidence": [self.booking(b) for b in evidence[:self.EVIDENCE_SHOWN]]}

    def booking(self, b: Booking) -> dict:
        try:
            account = self.run.account(b.account_id).label
        except KeyError:
            account = f"Konto {b.account_id}"
        return {"id": b.id, "date": b.booking_date.isoformat(), "amount_cents": b.amount_cents, "account": account,
                "counterparty": self.run.counterparty(b).name, "purpose": b.purpose}
