"""abo: a running periodic debit series in a category with role 'abo' - what it costs per year."""
from __future__ import annotations

from .finding import Finding
from .finding_detector import FindingDetector


class AboDetector(FindingDetector):
    kind = "abo"

    def findings(self) -> list[Finding]:
        result = []
        for s in self.running_debit_series():
            if self.run.series_category(s).role != "abo":
                continue
            earlier = self.earlier_parts(s)
            since = min((t.first_seen for t in earlier), default=s.first_seen)
            akte = self.run.series_akte(s)
            deadline = self.deadline(akte)
            action = f"Nutzt du {self.name(s.counterparty, 30)} noch? Wenn nicht: kündigen"
            action += f" ({deadline[1]})." if deadline else "."
            result.append(Finding(
                key=f"{self.kind}:{s.key}", kind=self.kind, title=self.series_title(s, since),
                detail=self.series_detail(s, earlier),
                annual_effect_cents=s.annual_cents, confidence=s.confidence, action=action,
                booking_ids=self.newest_first([*s.bookings, *(b for t in earlier for b in t.bookings)]),
                counterparty=s.counterparty.name, akte_key=akte,
                alt_keys=self.series_alt_keys(self.kind, s)))
        return result
