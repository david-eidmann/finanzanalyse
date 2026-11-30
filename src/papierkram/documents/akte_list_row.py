"""One line of 'papierkram akten list': an Akte with its contract deadlines, premium, the number of its
archived documents and their open deadlines (frist without tag erledigt), and the files still waiting
in its old dokumente/ folder (LegacyBacklog; not counted as documents until taken over)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ..contracts.akte_record import AkteRecord
from ..contracts.cancellation_deadline import CancellationDeadline
from ..contracts.contract_status import ContractStatus
from ..contracts.dated_note import DatedNote
from ..contracts.payment_interval import PaymentInterval
from ..contracts.premium import Premium
from ..core.money import Money
from .archive.deadline_entry import DeadlineEntry


@dataclass(frozen=True)
class AkteListRow:
    KIND_LABELS = {"sonderkuendigung": "Sonderkündigung", "frist": "Frist"}

    record: AkteRecord
    regular: CancellationDeadline | None     # next regular cancellation
    dated: tuple[DatedNote, ...]             # upcoming recorded deadlines (special rights, ...)
    premium: Premium | None
    documents: int                           # archived documents of this Akte
    document_deadlines: tuple[DeadlineEntry, ...] = ()   # open 'frist' entries of these documents
    legacy_pending: int = 0                  # files in akten/<akte>/dokumente/ not yet in the archive

    def deadlines(self) -> list[tuple[dt.date, str]]:
        """upcoming deadlines, earliest first: the regular cancellation, the recorded ones and the open
        deadlines of the Akte's documents (overdue ones too)"""
        result = [(n.date, self._labelled(n)) for n in self.dated] + self._document_deadlines()
        if self.regular is not None and not self.regular.anytime:
            result.append((self.regular.last_day, f"Kündigung zum {self.regular.term_end:%d.%m.%Y}"))
        return sorted(result)

    @property
    def next_deadline(self) -> tuple[dt.date, str] | None:
        found = self.deadlines()
        return found[0] if found else None

    def deadline_lines(self) -> list[str]:
        """first line for the table column, further deadlines below"""
        r = self.record
        if r.status in ("cancelled", "ended"):
            head = f"gekündigt, endet {r.term.end_date:%d.%m.%Y}" if r.status == "cancelled" else "beendet"
            return [head] + [f"{d:%d.%m.%Y} {self._short(text)}" for d, text in sorted(self._document_deadlines())]
        found = self.deadlines()
        if not found:
            return [self.regular.text() if self.regular else "unbekannt"]
        return [f"{d:%d.%m.%Y} {self._short(text)}" for d, text in found]

    def premium_text(self) -> str:
        p = self.premium
        if p is None:
            return "-"
        interval = PaymentInterval.name(p.interval_months) or f"{p.interval_months}-monatlich"
        return f"{Money.format(p.amount_cents)} {interval}"

    def next_premium(self, today: dt.date) -> Premium | None:
        """an announced premium change after today (e.g. next year's invoice already arrived)"""
        after = max(today, self.premium.valid_from) if self.premium else today
        later = [p for p in self.record.effective_premiums() if p.valid_from > after]
        return later[0] if later else None

    def _document_deadlines(self) -> list[tuple[dt.date, str]]:
        return [(e.date, f"Dokument {e.document.sha256[:8]}: {e.text}" + (" (überfällig)" if e.overdue else ""))
                for e in self.document_deadlines]

    @classmethod
    def _labelled(cls, note: DatedNote) -> str:
        label = cls.KIND_LABELS.get(note.kind, note.kind)
        return note.text if note.text.lower().startswith(label.lower()) else f"{label}: {note.text}"

    @staticmethod
    def _short(text: str, limit: int = 70) -> str:
        return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"

    def to_dict(self) -> dict:
        r = self.record
        p = self.premium
        return {
            "akte": r.akte_key, "titel": r.title, "anbieter": r.provider, "status": ContractStatus.german(r.status),
            "akte_toml": r.has_toml, "dokumente": self.documents,
            "nicht_uebernommen": self.legacy_pending,
            "vertragsnummer": r.contract_number,
            "kuendigung": None if self.regular is None else {
                "zum": self.regular.term_end.isoformat(), "spaetestens": self.regular.last_day.isoformat(),
                "jederzeit": self.regular.anytime},
            "termine": [{"datum": n.date.isoformat(), "art": n.kind, "text": n.text} for n in self.dated],
            "dokument_fristen": [e.to_dict() for e in self.document_deadlines],
            "naechste_frist": None if self.next_deadline is None else {
                "datum": self.next_deadline[0].isoformat(), "was": self.next_deadline[1]},
            "beitrag": None if p is None else {
                "ab": p.valid_from.isoformat(), "betrag_cents": p.amount_cents, "intervall_monate": p.interval_months,
                "jahr_cents": p.annual_cents},
            "ende": r.term.end_date.isoformat() if r.term.end_date else None,
        }
