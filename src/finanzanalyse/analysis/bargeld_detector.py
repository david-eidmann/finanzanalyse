"""bargeld: cash withdrawals (role 'bargeld') of the last 12 months - where the money goes is unknown."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class BargeldDetector(FindingDetector):
    kind = "bargeld"
    CONFIDENCE = 0.2

    def findings(self) -> list[Finding]:
        bookings = [b for b in self.with_role(("bargeld",)) if b.is_debit]
        total = -sum(b.amount_cents for b in bookings)
        if total <= 0:
            return []
        return [Finding(
            key=self.kind, kind=self.kind,
            title=f"Bargeld: {self.money(total)} in 12 Monaten ({len(bookings)} Abhebungen, "
                  f"im Schnitt {self.money(total // 12)} pro Monat)",
            detail=f"Abhebungen {self.window_text()}; größte {self.money(max(-b.amount_cents for b in bookings))}.",
            annual_effect_cents=total, confidence=self.CONFIDENCE,
            action="Weißt du ungefähr, wofür das Bargeld ging? Wenn ja: als gewollt markieren.",
            booking_ids=self.newest_first(bookings))]
