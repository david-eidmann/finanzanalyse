"""The state of one account for 'papierkram status': coverage, gaps, reconciliation."""
from __future__ import annotations

import dataclasses

from ..core.money import Money
from .reconciliation import Reconciliation


@dataclasses.dataclass
class AccountStatus:
    SHOWN_UNCONFIRMED = 10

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
    # bookings an export covering their day does not list: transaction_id, booking_date,
    # amount_cents, missing_in (file names)
    unconfirmed: list[dict] = dataclasses.field(default_factory=list)
    account_number: str = ""
    kind: str = ""
    closed_on: str | None = None    # account.closed_on ('papierkram konto schliessen')
    data_until: str | None = None   # last day the data reaches: last booking or end of the latest file period
    # closed: the stretch between data_until and the closing day no file covers (start, end), else None
    missing_before_close: tuple[str, str] | None = None
    silent_since: str | None = None  # open account: data_until, if older than the kind's limit (AccountSilence)
    silence_limit_days: int | None = None

    @property
    def has_findings(self) -> bool:
        """something Gunnar must look at: balances that do not add up, bookings an export denies"""
        return self.reconciliation.deviates or bool(self.unconfirmed)

    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        data["reconciliation"] = self.reconciliation.to_dict()
        return data

    def lines(self) -> list[str]:
        r = self.reconciliation
        out = [f"{self.label}" + (f" ({self.iban})" if self.iban else "")
               + (f" - geschlossen am {self._d(self.closed_on)}" if self.closed_on else "")]
        if self.other_ibans:
            out.append(f"  frühere IBAN: {', '.join(self.other_ibans)}")
        span = f"{self._d(self.first_booking)} bis {self._d(self.last_booking)}" if self.bookings else "keine"
        out.append(f"  Buchungen: {self.bookings} ({span}); {self.files} Datei(en), zuletzt importiert "
                   f"{self.last_import or '-'}")
        out.append(f"  Überlappung: {self.overlap_rows} Dateizeilen als bereits bekannt erkannt"
                   + (f" (davon {self.overlap_text_differs} mit abweichendem Text)" if self.overlap_text_differs else ""))
        out.extend(self._unconfirmed_lines())
        if self.transfers:
            out.append(f"  Umbuchungen mit eigenen Konten: {self.transfers}")
        out.extend(self._coverage_lines())
        if self.months_without_bookings:
            out.append(f"  Lücke: Monate ohne Buchung: {', '.join(self.months_without_bookings)}")
        if self.missing_statements:
            out.append(f"  Lücke: fehlende Kontoauszüge: {', '.join(self.missing_statements)}")
        out.extend(self._reconciliation_lines(r))
        out.extend(self._end_lines())
        return out

    def _end_lines(self) -> list[str]:
        """closed: the stretch up to the closing day no file covers; open: the hint when nothing came for long"""
        if self.missing_before_close:
            return [f"  Lücke bis zur Schließung: keine Datei reicht über {self._d(self.data_until)} hinaus, "
                    f"{self._span(self.missing_before_close)} fehlt (letzter Export bzw. Schlussauszug fehlt, "
                    "oder es gab bis zur Schließung keine Umsätze mehr)"]
        if self.silent_since:
            return [f"  Hinweis: seit {self._d(self.silent_since)} keine Datei/Buchung mehr (Grenze für diese Kontoart: "
                    f"{self.silence_limit_days} Tage) - neuen Export holen; ist das Konto geschlossen: "
                    f"'papierkram konto schliessen {self.account_number} --am JJJJ-MM-TT'"]
        return []

    def _unconfirmed_lines(self) -> list[str]:
        if not self.unconfirmed:
            return []
        out = [f"  ACHTUNG: {len(self.unconfirmed)} Buchung(en) fehlen in einem Export, der ihren Tag abdeckt - "
               "von der Bank umdatiert oder storniert (dann doppelt bzw. zu viel), oder der Export ist gefiltert:"]
        for u in self.unconfirmed[:self.SHOWN_UNCONFIRMED]:
            out.append(f"    {self._d(u['booking_date'])} {Money.format(u['amount_cents'])} "
                       f"(Buchung {u['transaction_id']}) fehlt in {', '.join(u['missing_in'])}")
        if len(self.unconfirmed) > self.SHOWN_UNCONFIRMED:
            out.append(f"    ... und {len(self.unconfirmed) - self.SHOWN_UNCONFIRMED} weitere (papierkram status --json)")
        return out

    def _coverage_lines(self) -> list[str]:
        c = self.coverage
        out = []
        if c["complete"]:
            out.append("  Vollständig abgedeckt: " + ", ".join(self._span(s) for s in c["complete"]))
        for span in c["uncovered"]:
            out.append(f"  Mögliche Lücke: keine Datei hat Buchungen zwischen {self._span(span)} "
                       "(fehlender Export oder einfach keine Umsätze)")
        for key, has, lacks in (("debits_only", "nur Belastungen", "Gutschriften"),
                                ("credits_only", "nur Gutschriften", "Belastungen")):
            for span in c.get(key, ()):
                out.append(f"  Lücke: {self._span(span)} nur aus gefiltertem Export ({has}) - "
                           f"{lacks} fehlen, Summen dieses Zeitraums sind einseitig; Kontoauszüge (PDF) ergänzen")
        return out

    def _reconciliation_lines(self, r: Reconciliation) -> list[str]:
        if r.checkpoints == 0:
            return ["  Saldenabgleich: NICHT GEPRÜFT - kein Kontostand bekannt, die Vollständigkeit der "
                    f"{self.bookings} Buchungen ist nicht belegt"]
        out = []
        if not r.steps:
            out.append(f"  Saldenabgleich: NICHT GEPRÜFT - nur ein Kontostand bekannt ({r.checkpoints} Angabe(n)), "
                       "kein Abschnitt prüfbar")
        elif not r.failed:
            out.append(f"  Saldenabgleich: OK - {len(r.steps)} Abschnitt(e) zwischen {r.checkpoints} Kontoständen "
                       f"({self._d(r.steps[0].date_from)} bis {self._d(r.steps[-1].date_to)}) stimmen auf den Cent; "
                       f"damit geprüft: {r.checked_bookings} von {r.total_bookings} Buchungen")
        else:
            out.append(f"  Saldenabgleich: ABWEICHUNG in {len(r.failed)} von {len(r.steps)} Abschnitten")
            for s in r.failed:
                out.append(f"    {self._d(s.date_from)} -> {self._d(s.date_to)}: Saldo ändert sich um "
                           f"{Money.format(s.expected)}, gebucht sind {Money.format(s.booked)} "
                           f"({s.bookings} Buchungen), Differenz {Money.format(s.difference)}")
        for c in r.conflicts:
            out.append(f"    ABWEICHUNG: am {self._d(c['date'])} verschiedene Kontostände: "
                       + ", ".join(Money.format(v) for v in c["balances"]))
        if r.unchecked_before:
            out.append(f"    {r.unchecked_before} Buchungen bis zum ersten bekannten Kontostand "
                       f"({self._d(r.unchecked_until)}) ungeprüft")
        if r.opening_balance is not None:
            gaps = self.coverage["uncovered"] or self.coverage["filtered_only"]
            out.append(f"    rechnerischer Kontostand vor der ersten Buchung ({self._d(r.opening_date)}): "
                       f"{Money.format(r.opening_balance)}"
                       + (" - nur richtig, wenn in den Lücken oben nichts fehlt" if gaps else ""))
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
