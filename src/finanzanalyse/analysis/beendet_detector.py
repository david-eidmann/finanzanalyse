"""beendet: a periodic series that ended within the last 6 months (no effect, information). A series
continued by another one (new spelling, new mandate) has not ended."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector
from .series_continuation import SeriesContinuation


class BeendetDetector(FindingDetector):
    kind = "beendet"
    MONTHS = 6

    def findings(self) -> list[Finding]:
        continuation = SeriesContinuation(self.run.series)
        result = []
        for s in self.run.series:
            if (s.status != "ended" or not s.is_periodic or self.series_is_own(s)
                    or s.last_seen < self.window(self.MONTHS)[0] or continuation.successor(s)):
                continue
            if s.direction == "debit":
                title = f"{self.name(s.counterparty)}: {s.interval_label}e Abbuchung beendet (zuletzt {self.date(s.last_seen)})"
                action = "Gekündigt? Dann ist nichts zu tun; sonst: warum bucht der Anbieter nicht mehr ab?"
            else:
                title = f"{self.name(s.counterparty)}: Zahlungseingang beendet (zuletzt {self.date(s.last_seen)})"
                action = "Fällt diese Einnahme dauerhaft weg?"
            result.append(Finding(
                key=f"{self.kind}:{s.key}", kind=self.kind, title=title,
                detail=f"{self.series_detail(s)} Bisher {self.money(s.annual_cents)} pro Jahr.",
                annual_effect_cents=0, confidence=s.confidence, action=action,
                booking_ids=self.newest_first(s.bookings[-6:]), counterparty=s.counterparty.name,
                akte_key=self.run.series_akte(s), alt_keys=self.series_alt_keys(self.kind, s)))
        return result
