"""unklar: one finding for the bookings of the last 12 months without a category (role 'unklar'),
with count, volume and the largest payees - the way out is 'papierkram categorize --unclear'."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class UnklarDetector(FindingDetector):
    kind = "unklar"
    CONFIDENCE = 1.0

    def findings(self) -> list[Finding]:
        bookings = [b for b in self.run.bookings if self.category(b).is_unclear and not b.is_own_transfer
                    and self.within(b)]
        if not bookings:
            return []
        volume = sum(abs(b.amount_cents) for b in bookings)
        return [Finding(
            key=self.kind, kind=self.kind,
            title=f"{len(bookings)} Buchungen der letzten 12 Monate ohne Kategorie ({self.money(volume)} Umsatz)",
            detail=f"{self.window_text()}; am meisten (Abbuchungen): {self.biggest(b for b in bookings if b.is_debit) or '-'}.",
            annual_effect_cents=0, confidence=self.CONFIDENCE,
            action="Durchgehen mit 'papierkram categorize --unclear' und Regeln in regeln/regeln.toml ergänzen.",
            booking_ids=self.newest_first(bookings))]
