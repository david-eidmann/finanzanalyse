"""doppelzahlung: two payments of a debit series in the same period (series.double_payments) within the
last 24 months, both of exactly the same amount (different amounts are two purchases, not a double
payment). A series with double payments in many periods holds two contracts, not mistakes.
Effect: the amount paid twice."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class DoppelzahlungDetector(FindingDetector):
    kind = "doppelzahlung"
    MONTHS = 24
    CONFIDENCE = 0.6
    MAX_PAIRS = 2              # more pairs in one series: a second contract at the same payee

    def findings(self) -> list[Finding]:
        by_id = self.run.bookings_by_id()
        result = []
        for s in self.run.series:
            if (s.direction != "debit" or self.series_is_own(s) or not s.is_periodic
                    or len(s.double_payments) > self.MAX_PAIRS):
                continue
            for first_id, second_id in s.double_payments:
                first, second = by_id[first_id], by_id[second_id]
                if not self.within(second, self.MONTHS) or first.amount_cents != second.amount_cents:
                    continue
                result.append(Finding(
                    key=f"{self.kind}:{first_id}-{second_id}", kind=self.kind,
                    title=(f"{self.name(s.counterparty)}: zweimal abgebucht im {self.month(second.booking_date)} "
                           f"({self.money(first.amount_cents)} und {self.money(second.amount_cents)})"),
                    detail=(f"Abbuchungen am {self.date(first.booking_date)} und {self.date(second.booking_date)}; "
                            f"sonst {self.money(s.typical_cents)} {s.interval_label}."),
                    annual_effect_cents=-second.amount_cents, confidence=self.CONFIDENCE,
                    action="Doppelt bezahlt? Wenn ja: Erstattung anfordern (Lastschrift bis 8 Wochen nach Abbuchung "
                           "über die Bank zurückholbar).",
                    booking_ids=(second_id, first_id), counterparty=s.counterparty.name))
        return result
