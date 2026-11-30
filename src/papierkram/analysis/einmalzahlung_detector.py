"""einmalzahlung: a debit of at least 1,000 EUR in the last 12 months that belongs to no recurring
series and is no own transfer. Without a clear category it is a question, else a note."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class EinmalzahlungDetector(FindingDetector):
    kind = "einmalzahlung"
    MIN_CENTS = 100_000
    QUESTION_ROLES = ("unklar", "privat", "haendler_unbekannt")
    CONFIDENCE_QUESTION = 0.4
    CONFIDENCE_NOTE = 0.1
    PURPOSE_CHARS = 80

    def findings(self) -> list[Finding]:
        in_series = {b.id for s in self.run.series for b in s.bookings}
        result = []
        for b in self.run.bookings:
            amount = self.spending(b)
            if amount < self.MIN_CENTS or b.id in in_series or not self.within(b):
                continue
            category = self.category(b)
            cp = self.run.counterparty(b)
            question = category.role in self.QUESTION_ROLES
            purpose = " ".join(b.purpose.split())[:self.PURPOSE_CHARS]
            result.append(Finding(
                key=f"{self.kind}:{b.id}", kind=self.kind,
                title=f"{self.name(cp)}: {self.money(amount)} am {self.date(b.booking_date)}",
                detail=f"Einzelzahlung, Kategorie {category.path}" + (f"; Verwendungszweck: {purpose}" if purpose else "")
                       + ".",
                annual_effect_cents=amount,
                confidence=self.CONFIDENCE_QUESTION if question else self.CONFIDENCE_NOTE,
                action=("Wofür war diese Zahlung?" if question
                        else "Bekannt und einmalig? Dann als gewollt markieren."),
                booking_ids=(b.id,), counterparty=cp.name))
        return result
