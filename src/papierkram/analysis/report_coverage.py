"""The data coverage part of the report: per bank account the period, completeness, balance and
gaps, and how much of the bookings the rules could categorise (docs/analysis.md, "Bericht")."""
from __future__ import annotations

from .account_coverage import AccountCoverage
from .analysis_run import AnalysisRun
from .categorize_result import CategorizeResult
from .german_format import GermanFormat as G


class ReportCoverage:
    NOTES = ("Nur Buchungen der importierten Konten: Zahlungen von anderen Konten, Karten oder bar fehlen.",
             "Kontostand = letzter Saldo laut Kontoauszug, fortgeschrieben mit den späteren Buchungen.")

    def __init__(self, run: AnalysisRun, categorized: CategorizeResult):
        self.run, self.categorized = run, categorized

    def build(self) -> dict:
        r = self.categorized
        return {"accounts": [self._account(c) for c in self.run.coverage],
                "categorized": {"bookings": r.bookings, "unclear": r.unclear,
                                "share_count": round(r.unclear_share, 4), "volume_cents": r.total_volume_cents,
                                "unclear_volume_cents": r.unclear_volume_cents,
                                "share_volume": round(r.unclear_volume_share, 4)},
                "notes": list(self.NOTES)}

    @staticmethod
    def _account(c: AccountCoverage) -> dict:
        notes = [f"Lücke {G.date(a.isoformat())} - {G.date(b.isoformat())}" for a, b in c.uncovered]
        notes += [f"nur Lastschriften {G.date(a.isoformat())} - {G.date(b.isoformat())}" for a, b in c.debits_only]
        if not c.complete and not c.debits_only and c.bookings:
            notes.append("keine Angabe zur Vollständigkeit")
        if c.closed_on:
            notes.append(f"geschlossen am {G.date(c.closed_on.isoformat())}")
        balance = None if c.balance is None else f"{G.money(c.balance[1])} am {G.date(c.balance[0].isoformat())}"
        return {"label": c.label, "kind": c.kind, "from": c.start and c.start.isoformat(),
                "to": c.end and c.end.isoformat(), "bookings": c.bookings,
                "complete_from": c.complete_from and c.complete_from.isoformat(),
                "balance_text": balance, "notes": notes}
