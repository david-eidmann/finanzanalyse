"""kuendigungsfrist: an active Akte whose next regular cancellation deadline or a recorded special one
([[termin]] sonderkuendigung/frist) lies within the next 90 days. Effect: the annual premium."""
from __future__ import annotations

from collections import Counter

from .finding import Finding
from .finding_detector import FindingDetector


class KuendigungsfristDetector(FindingDetector):
    kind = "kuendigungsfrist"
    DAYS = 90
    CONFIDENCE = 0.9

    def findings(self) -> list[Finding]:
        result = []
        today = self.run.today
        linked = Counter(self.run.akte_links.values())
        for akte_key, record in sorted(self.akten.items()):
            near = [d for d in self.deadlines(akte_key) if (d[0] - today).days <= self.DAYS]
            if not near:
                continue
            day = near[0][0]
            text = "; ".join(t for _, t in near)
            series = [s for s in self.run.series if s.status in self.ACTIVE and s.direction == "debit"
                      and s.is_periodic and self.run.series_akte(s) == akte_key]
            premium = record.current_premium(today)
            if series:
                annual = sum(s.annual_cents for s in series)
                basis = f"Beitrag laut Abbuchungen {self.money(annual)} pro Jahr"
            elif premium is not None:
                annual = premium.annual_cents
                basis = f"Beitrag laut Akte {self.money(annual)} pro Jahr"
            else:
                annual, basis = 0, "Beitrag unbekannt"
            days = (day - today).days
            evidence = [b for b in self.run.bookings if self.run.akte_links.get(b.id) == akte_key]
            result.append(Finding(
                key=f"{self.kind}:{akte_key}@{day.isoformat()}", kind=self.kind,
                title=f"{record.title}: Kündigung bis {self.date(day)} möglich (noch {days} Tage)",
                detail=f"{text}. {basis}; {linked.get(akte_key, 0)} Buchungen mit der Akte verknüpft.",
                annual_effect_cents=annual, confidence=self.CONFIDENCE,
                action=f"Behalten oder kündigen? Entscheidung bis {self.date(day)}.",
                booking_ids=self.newest_first(evidence[-12:]), counterparty=record.provider, akte_key=akte_key))
        return result
