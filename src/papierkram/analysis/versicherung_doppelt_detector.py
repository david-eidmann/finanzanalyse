"""versicherung_doppelt: two or more running insurance series with the same insurance kind at
different counterparties - a possible overlap; the effect is the smaller annual premium."""
from __future__ import annotations

from collections import defaultdict

from .finding import Finding
from .finding_detector import FindingDetector
from .recurring_series import RecurringSeries


class VersicherungDoppeltDetector(FindingDetector):
    kind = "versicherung_doppelt"
    CONFIDENCE = 0.5

    def findings(self) -> list[Finding]:
        by_kind: dict[str, dict[str, RecurringSeries]] = defaultdict(dict)
        for s in self.running_debit_series():
            category = self.run.series_category(s)
            if category.role == "versicherung" and category.insurance_kind:
                known = by_kind[category.insurance_kind].get(s.counterparty.key)
                if known is None or s.annual_cents > known.annual_cents:
                    by_kind[category.insurance_kind][s.counterparty.key] = s
        result = []
        for insurance_kind, series in sorted(by_kind.items()):
            if len(series) < 2:
                continue
            ordered = sorted(series.values(), key=lambda s: (-s.annual_cents, s.key))
            names = " und ".join(f"{self.name(s.counterparty, 30)} ({self.money(s.annual_cents)}/Jahr)"
                                 for s in ordered)
            label = self.run.series_category(ordered[0]).name
            result.append(Finding(
                key=f"{self.kind}:{insurance_kind}", kind=self.kind,
                title=f"{len(ordered)} laufende Versicherungen der Art {label}: {names}",
                detail="; ".join(f"{self.name(s.counterparty, 30)}: {self.money(s.typical_cents)} "
                                 f"{s.interval_label} seit {self.month(s.first_seen)}" for s in ordered) + ".",
                annual_effect_cents=ordered[-1].annual_cents, confidence=self.CONFIDENCE,
                action="Versichern beide dasselbe Risiko? Wenn ja: eine kündigen; wenn nicht (z. B. zwei Fahrzeuge): "
                       "als gewollt markieren.",
                booking_ids=self.newest_first(b for s in ordered for b in s.bookings[-3:]),
                counterparty=ordered[-1].counterparty.name))
        return result
