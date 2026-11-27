"""bankgebuehr: bank and card fees (role 'bankgebuehr') of the last 12 months, refunds netted."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class BankgebuehrDetector(FindingDetector):
    kind = "bankgebuehr"
    CONFIDENCE = 0.6
    MIN_CENTS = 1000

    def findings(self) -> list[Finding]:
        bookings = self.with_role(("bankgebuehr",))
        total = -sum(b.amount_cents for b in bookings)
        if total < self.MIN_CENTS:
            return []
        return [Finding(
            key=self.kind, kind=self.kind,
            title=f"Bank- und Kartenentgelte: {self.money(total)} in 12 Monaten",
            detail=f"{len(bookings)} Buchungen {self.window_text()}; am meisten: {self.biggest(bookings)}.",
            annual_effect_cents=total, confidence=self.CONFIDENCE,
            action="Sind diese Entgelte so vereinbart (Kontomodell, Karten)? Wenn ja: als gewollt markieren.",
            booking_ids=self.newest_first(bookings))]
