"""sollzins: overdraft interest (role 'sollzins') of the last 12 months."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class SollzinsDetector(FindingDetector):
    kind = "sollzins"
    CONFIDENCE = 0.9

    def findings(self) -> list[Finding]:
        bookings = self.with_role(("sollzins",))
        total = -sum(b.amount_cents for b in bookings)
        if total <= 0:
            return []
        months = sorted({b.month for b in bookings})
        return [Finding(
            key=self.kind, kind=self.kind,
            title=f"Überziehungszinsen: {self.money(total)} in 12 Monaten",
            detail=(f"{len(bookings)} Zinsbuchungen {self.window_text()}, in {len(months)} Monaten "
                    f"(zuletzt {self.month(max(b.booking_date for b in bookings))})."),
            annual_effect_cents=total, confidence=self.CONFIDENCE,
            action="In welchen Monaten war das Konto im Minus? Reicht dort ein höherer Puffer auf dem Girokonto?",
            booking_ids=self.newest_first(bookings))]
