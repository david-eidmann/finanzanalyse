"""The section 'ordnung' of 'scan stand': the page accounting of the current plan (scan/stapel.json) - from
the cache only, no API, nothing written. Built as GroupingStatus(store) by ScanStatus.SECTIONS. The chunk
mode is the default 'danach' (ScanStatus passes no settings; Gunnar's stack is 'danach')."""
from __future__ import annotations

from ..scan_settings import ScanSettings
from .page_accounting import PageAccounting
from .scan_plan import ScanPlan


class GroupingStatus:
    def __init__(self, store, separator_side: str = ScanSettings.separator_side):
        self.plan = ScanPlan.load(store.paths.plan_file)
        self.accounting = PageAccounting.of_store(store, self.plan, separator_side)
        self.summary = self.accounting.summary()

    def lines(self) -> list[str]:
        s = self.summary
        if self.plan.origin is None and not self.plan.documents:
            return ["Ordnung: noch nicht geordnet ('scan lauf' ordnet nach dem Lesen)"]
        lines = [f"Ordnung: {s.documents} Dokumente aus {s.document_pages} Seiten; leer {s.empty}, Sichtschutz "
                 f"{s.privacy}, Trenner {s.separators}, Dubletten {s.duplicates}, unklar {s.unclear}",
                 f"  fehlende Seiten {s.missing_pages}, Dokumente ohne Bereich (Trennzettel fehlt noch) "
                 f"{s.open_documents}" + ("" if s.balanced else " - SEITENBILANZ STIMMT NICHT")]
        if s.removed_documents:
            lines.append(f"  von Gunnar aus dem Archiv entfernt: {s.removed_documents} Dokument(e) mit "
                         f"{s.removed_pages} Seite(n) (kein Fehler)")
        lines += [f"  Problem: {p}" for p in self.accounting.problems]
        return lines

    def to_dict(self) -> dict:
        return {**self.summary.to_dict(), "probleme": list(self.accounting.problems),
                "von_gunnar_entfernt": [{"dokument": f"D{nr}", "grund": why}
                                        for nr, why in sorted(self.accounting.removed.items())],
                "ordnung": self.plan.origin.to_dict() if self.plan.origin else None}
