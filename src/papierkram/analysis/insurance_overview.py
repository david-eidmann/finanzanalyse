"""The insurance overview of the report (docs/analysis.md, "Versicherungen"): the running periodic
debit series of role versicherung plus the active Akten of area 'versicherung' without such a series,
the next deadline from the Akte, and the neutral checklist of InsuranceChecklist."""
from __future__ import annotations

import datetime as dt

from ..contracts.akte_record import AkteRecord
from ..contracts.deadline_calculator import DeadlineCalculator
from .analysis_run import AnalysisRun
from .insurance_checklist import InsuranceChecklist
from .recurring_series import RecurringSeries


class InsuranceOverview:
    AREA = "versicherung"
    NOTE = ("Übersicht der Zahlungen und Akten, die die Daten zeigen - keine Beratung. 'erkannt' heißt: eine "
            "regelmäßige Zahlung oder eine Akte dieser Art ist vorhanden; 'nicht erkannt' heißt nur, dass die "
            "importierten Konten und die Akten keine zeigen. Policen, die von einem anderen Konto oder vom "
            "Arbeitgeber bezahlt werden, sind hier nicht zu sehen.")
    NOTE_KINDS = {"sonderkuendigung": "Sonderkündigung", "frist": "Frist"}

    def __init__(self, run: AnalysisRun, akten: list[AkteRecord], today: dt.date | None = None):
        self.run, self.today = run, today or run.today
        self.akten = {a.akte_key: a for a in akten}
        self._deadlines = DeadlineCalculator()

    def series(self) -> list[RecurringSeries]:
        return [s for s in self.run.series
                if s.direction == "debit" and s.is_periodic and s.status != "ended"
                and self.run.series_category(s).role == "versicherung"]

    def build(self) -> dict:
        contracts, by_series, by_akte, linked = [], {}, {}, set()
        for s in self.series():
            akte = self.akten.get(self.run.series_akte(s) or "")
            kind = self.run.series_category(s).insurance_kind or (akte and InsuranceChecklist.kind_of_akte(akte.kind))
            if akte is not None:
                linked.add(akte.akte_key)
            if kind:
                by_series.setdefault(kind, s.counterparty.name)
            contracts.append(self._contract(s.counterparty.name, kind, s.annual_cents, s.interval_label,
                                            s.last_seen.isoformat(), akte, s.status_label,
                                            "Betrag schwankt" if s.amount_kind == "variable" else None))
        for akte in sorted(self.akten.values(), key=lambda a: a.akte_key):
            if akte.area != self.AREA or akte.status != "active":
                continue
            kind = InsuranceChecklist.kind_of_akte(akte.kind)
            if kind:
                by_akte.setdefault(kind, akte.akte_key)
            if akte.akte_key not in linked:
                contracts.append(self._akte_contract(akte, kind))
        contracts.sort(key=lambda c: (-(c["annual_cents"] or 0), c["name"]))
        return {"annual_total_cents": sum(c["annual_cents"] or 0 for c in contracts), "contracts": contracts,
                "checklist": InsuranceChecklist(by_series, by_akte).items(), "note": self.NOTE}

    # --- one contract --------------------------------------------------------------------
    def _akte_contract(self, akte: AkteRecord, kind: str | None) -> dict:
        premium = akte.current_premium(self.today)
        if premium is None:
            return self._contract(akte.title or akte.akte_key, kind, None, "–", None, akte, "laut Akte",
                                  "keine Zahlung in den Konten gefunden, Beitrag unbekannt")
        return self._contract(akte.title or akte.akte_key, kind, premium.annual_cents,
                              RecurringSeries.INTERVAL_LABELS.get(premium.interval_months, f"alle {premium.interval_months} Monate"),
                              None, akte, "laut Akte", "keine Zahlung in den Konten gefunden, Beitrag laut Akte")

    def _contract(self, name: str, kind: str | None, annual: int | None, interval_label: str,
                  last_paid: str | None, akte: AkteRecord | None, status_label: str, note: str | None) -> dict:
        deadline, text = self._deadline(akte) if akte is not None else (None, None)
        return {"name": name, "kind_label": InsuranceChecklist.label(kind), "annual_cents": annual,
                "interval_label": interval_label, "last_paid": last_paid,
                "akte_key": None if akte is None else akte.akte_key, "status_label": status_label,
                "deadline": deadline, "deadline_text": text, "note": note}

    def _deadline(self, akte: AkteRecord) -> tuple[str | None, str | None]:
        """the earliest coming deadline: the next regular cancellation date or a dated [[termin]]"""
        candidates = []
        regular = self._deadlines.next_deadline(akte.term, self.today)
        if regular is not None:
            candidates.append((regular.last_day, f"Kündigung {regular.text()}"))
        for note in akte.notes:
            if note.is_deadline and note.date >= self.today:
                candidates.append((note.date, f"{self.NOTE_KINDS[note.kind]}: {note.text}"))
        if not candidates:
            return None, None
        day, text = min(candidates, key=lambda c: c[0])
        return day.isoformat(), text
