"""The state of one account for 'finanz status': coverage, gaps, reconciliation."""
from __future__ import annotations

import dataclasses

from ..core.money import Money
from .reconciliation import Reconciliation


@dataclasses.dataclass
class AccountStatus:
    account_id: int
    label: str                      # 'Girokonto Sparkasse 12345678'
    iban: str | None
    other_ibans: list[str]
    bookings: int
    first_booking: str | None
    last_booking: str | None
    files: int
    last_import: str | None
    overlap_rows: int               # file rows that confirmed an existing booking
    overlap_text_differs: int       # ... of which with differing text
    transfers: int                  # bookings to/from an own account
    coverage: dict[str, list[tuple[str, str]]]
    months_without_bookings: list[str]
    missing_statements: list[str]
    reconciliation: Reconciliation

    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        data["reconciliation"] = self.reconciliation.to_dict()
        return data

    def lines(self) -> list[str]:
        r = self.reconciliation
        out = [f"{self.label}" + (f" ({self.iban})" if self.iban else "")]
        if self.other_ibans:
            out.append(f"  frühere IBAN: {', '.join(self.other_ibans)}")
        span = f"{self._d(self.first_booking)} bis {self._d(self.last_booking)}" if self.bookings else "keine"
        out.append(f"  Buchungen: {self.bookings} ({span}); {self.files} Datei(en), zuletzt importiert "
                   f"{self.last_import or '-'}")
        out.append(f"  Überlappung: {self.overlap_rows} Dateizeilen als bereits bekannt erkannt"
                   + (f" (davon {self.overlap_text_differs} mit abweichendem Text)" if self.overlap_text_differs else ""))
        if self.transfers:
            out.append(f"  Umbuchungen mit eigenen Konten: {self.transfers}")
        out.extend(self._coverage_lines())
        if self.months_without_bookings:
            out.append(f"  Lücke: Monate ohne Buchung: {', '.join(self.months_without_bookings)}")
        if self.missing_statements:
            out.append(f"  Lücke: fehlende Kontoauszüge: {', '.join(self.missing_statements)}")
        out.extend(self._reconciliation_lines(r))
        return out

    def _coverage_lines(self) -> list[str]:
        c = self.coverage
        out = []
        if c["complete"]:
            out.append("  Vollständig abgedeckt: " + ", ".join(self._span(s) for s in c["complete"]))
        for span in c["uncovered"]:
            out.append(f"  Mögliche Lücke: keine Datei hat Buchungen zwischen {self._span(span)} "
                       "(fehlender Export oder einfach keine Umsätze)")
        for span in c["filtered_only"]:
            out.append(f"  Lücke: {self._span(span)} nur aus gefiltertem Export (nur Belastungen) - "
                       "Gutschriften fehlen, Kontoauszüge (PDF) ergänzen")
        return out

    def _reconciliation_lines(self, r: Reconciliation) -> list[str]:
        if r.checkpoints == 0:
            return ["  Saldenabgleich: kein Kontostand bekannt - nicht prüfbar"]
        out = []
        if not r.steps:
            out.append(f"  Saldenabgleich: nur ein Kontostand bekannt ({r.checkpoints} Angabe(n)), kein Abschnitt prüfbar")
        elif r.ok:
            out.append(f"  Saldenabgleich: OK - {len(r.steps)} Abschnitt(e) zwischen {r.checkpoints} Kontoständen "
                       f"({self._d(r.steps[0].date_from)} bis {self._d(r.steps[-1].date_to)}) stimmen auf den Cent")
        else:
            out.append(f"  Saldenabgleich: ABWEICHUNG in {len(r.failed)} von {len(r.steps)} Abschnitten")
            for s in r.failed:
                out.append(f"    {self._d(s.date_from)} -> {self._d(s.date_to)}: Saldo ändert sich um "
                           f"{Money.format(s.expected)}, gebucht sind {Money.format(s.booked)} "
                           f"({s.bookings} Buchungen), Differenz {Money.format(s.difference)}")
        for c in r.conflicts:
            out.append(f"    ABWEICHUNG: am {self._d(c['date'])} verschiedene Kontostände: "
                       + ", ".join(Money.format(v) for v in c["balances"]))
        if r.opening_balance is not None:
            out.append(f"    rechnerischer Kontostand vor der ersten Buchung ({self._d(r.opening_date)}): "
                       f"{Money.format(r.opening_balance)}")
        if r.unchecked_bookings:
            out.append(f"    {r.unchecked_bookings} Buchungen nach dem letzten bekannten Kontostand "
                       f"({self._d(r.unchecked_after)}) noch ungeprüft")
        return out

    @staticmethod
    def _d(iso: str | None) -> str:
        return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso else "-"

    @classmethod
    def _span(cls, span: tuple[str, str]) -> str:
        return f"{cls._d(span[0])}-{cls._d(span[1])}"
