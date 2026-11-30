"""ausgeblieben: a periodic series whose next payment is overdue. A missing debit is information (the
contract may have ended); a missing credit is income that did not arrive. Effect: the annual amount."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector
from .series_continuation import SeriesContinuation


class AusgebliebenDetector(FindingDetector):
    kind = "ausgeblieben"
    CONFIDENCE = 0.4

    def findings(self) -> list[Finding]:
        continuation = SeriesContinuation(self.run.series)
        result = []
        for s in self.run.series:
            if s.status != "overdue" or not s.is_periodic or self.series_is_own(s) or continuation.successor(s):
                continue
            name = self.name(s.counterparty)
            expected = self.date(s.next_expected) if s.next_expected else "–"
            if s.direction == "debit":
                title = f"{name}: {s.interval_label}e Abbuchung über {self.money(s.typical_cents)} seit {expected} ausgeblieben"
                action = "Ist der Vertrag beendet? Wenn ja: nichts zu tun; sonst: steht eine Rechnung offen?"
            else:
                title = f"{name}: Zahlungseingang über {self.money(s.typical_cents)} seit {expected} ausgeblieben"
                action = "Fällt die Zahlung bewusst weg? Wenn nicht: beim Zahler nachfragen."
            result.append(Finding(
                key=f"{self.kind}:{s.key}", kind=self.kind, title=title, detail=self.series_detail(s),
                annual_effect_cents=s.annual_cents, confidence=self.CONFIDENCE, action=action,
                booking_ids=self.newest_first(s.bookings[-6:]), counterparty=s.counterparty.name,
                akte_key=self.run.series_akte(s), alt_keys=self.series_alt_keys(self.kind, s)))
        return result
