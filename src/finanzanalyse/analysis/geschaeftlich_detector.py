"""geschaeftlich: business-looking bookings (role 'geschaeft') of the last 12 months on the private
accounts - flagged, not judged."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class GeschaeftlichDetector(FindingDetector):
    kind = "geschaeftlich"
    CONFIDENCE = 0.5

    def findings(self) -> list[Finding]:
        bookings = self.with_role(("geschaeft",))
        if not bookings:
            return []
        out = -sum(b.amount_cents for b in bookings if b.is_debit)
        income = sum(b.amount_cents for b in bookings if not b.is_debit)
        return [Finding(
            key=self.kind, kind=self.kind,
            title=f"Geschäftlich wirkende Buchungen: {len(bookings)} in 12 Monaten "
                  f"({self.money(out)} Ausgaben, {self.money(income)} Einnahmen)",
            detail=f"{self.window_text()}; am meisten: {self.biggest(b for b in bookings if b.is_debit) or '-'}.",
            annual_effect_cents=out, confidence=self.CONFIDENCE,
            action="Gehören diese Buchungen zur Gärtnerei?",
            booking_ids=self.newest_first(bookings))]
