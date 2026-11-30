"""trend: a counterparty whose spending in the last 12 months exceeds the 12 months before by at least
30 % and 300 EUR (needs 24 complete months). Effect: the increase. Roles with their own detector
(cash, fees, interest, dunning) are left to those, and so are payments of periodic series (contracts:
preiserhoehung) and large one-offs (einmalzahlung)."""
from __future__ import annotations

from collections import defaultdict

from .booking import Booking
from .einmalzahlung_detector import EinmalzahlungDetector
from .finding import Finding
from .finding_detector import FindingDetector


class TrendDetector(FindingDetector):
    kind = "trend"
    MIN_INCREASE = 0.3
    MIN_CENTS = 30_000
    MIN_BEFORE_CENTS = 10_000      # less before: a new payee or a changed bank spelling, not a trend
    CONFIDENCE = 0.5
    OWN_DETECTOR_ROLES = ("bargeld", "bankgebuehr", "sollzins", "inkasso", "darlehen_zins")

    def findings(self) -> list[Finding]:
        since = self.data_since()
        if since is None or since > self.window(12, 12)[0]:
            return []
        last: dict[str, list[Booking]] = defaultdict(list)
        before: dict[str, list[Booking]] = defaultdict(list)
        periodic = {b.id for s in self.run.series if s.is_periodic for b in s.bookings}
        for b in self.run.bookings:
            amount = self.spending(b)
            if (amount == 0 or amount >= EinmalzahlungDetector.MIN_CENTS or b.id in periodic
                    or self.category(b).role in self.OWN_DETECTOR_ROLES):
                continue
            key = self.run.counterparty(b).key
            if self.within(b):
                last[key].append(b)
            elif self.within(b, 12, 12):
                before[key].append(b)
        result = []
        for key, bookings in sorted(last.items()):
            now = sum(self.spending(b) for b in bookings)
            then = sum(self.spending(b) for b in before.get(key, ()))
            increase = now - then
            if then < self.MIN_BEFORE_CENTS or increase < self.MIN_CENTS or increase < then * self.MIN_INCREASE:
                continue
            cp = self.run.counterparty(bookings[-1])
            result.append(Finding(
                key=f"{self.kind}:{key}", kind=self.kind,
                title=(f"{self.name(cp)}: {self.money(now)} in 12 Monaten, {self.pct(increase * 100 / then)} "
                       f"gegenüber den 12 Monaten davor ({self.money(then)})"),
                detail=(f"{len(bookings)} Buchungen {self.window_text()} gegenüber {len(before.get(key, ()))} davor; "
                        f"größte zuletzt {self.money(max(self.spending(b) for b in bookings))}."),
                annual_effect_cents=increase, confidence=self.CONFIDENCE,
                action="Mehr gekauft oder teurer geworden? Wenn es so gewollt ist: als gewollt markieren.",
                booking_ids=self.newest_first(bookings), counterparty=cp.name,
                alt_keys=self.counterparty_alt_keys(self.kind, cp)))
        return result
