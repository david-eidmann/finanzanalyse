"""neu: a periodic debit series that started recently (status 'new'). Subscriptions are reported by
the abo detector already; a series that only continues another one (new spelling, new mandate) is no news."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector
from .series_continuation import SeriesContinuation


class NeuDetector(FindingDetector):
    kind = "neu"

    def findings(self) -> list[Finding]:
        continuation = SeriesContinuation(self.run.series)
        result = []
        for s in self.running_debit_series():
            if s.status != "new" or self.run.series_category(s).role == "abo" or continuation.predecessor(s):
                continue
            category = self.run.series_category(s)
            result.append(Finding(
                key=f"{self.kind}:{s.key}", kind=self.kind, title=f"Neu: {self.series_title(s)}",
                detail=f"{self.series_detail(s)} Kategorie {category.path}.",
                annual_effect_cents=s.annual_cents, confidence=s.confidence,
                action=("Bewusst abgeschlossen? Wenn ja: als gewollt markieren"
                        + (" und eine Akte anlegen (papierkram akten new …)." if category.fixed else ".")),
                booking_ids=self.newest_first(s.bookings), counterparty=s.counterparty.name,
                akte_key=self.run.series_akte(s), alt_keys=self.series_alt_keys(self.kind, s)))
        return result
