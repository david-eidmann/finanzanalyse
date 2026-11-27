"""inkasso: dunning fees, debt collection and returned debits within 24 months (role 'inkasso' or the
purpose says so), one finding per counterparty. Effect: the sum of the last 12 months."""
from __future__ import annotations

import re
from collections import defaultdict

from .booking import Booking
from .finding import Finding
from .finding_detector import FindingDetector


class InkassoDetector(FindingDetector):
    kind = "inkasso"
    MONTHS = 24
    CONFIDENCE = 0.8
    PATTERN = re.compile(r"mahn|inkasso|r(ü|ue)cklastschrift", re.IGNORECASE)
    OTHER_DETECTOR_ROLES = ("bankgebuehr", "sollzins")   # already counted there

    def findings(self) -> list[Finding]:
        by_key: dict[str, list[Booking]] = defaultdict(list)
        for b in self.run.bookings:
            if b.is_debit and not self.is_own(b) and self.within(b, self.MONTHS) and self._hit(b):
                by_key[self.run.counterparty(b).key].append(b)
        result = []
        for key, bookings in sorted(by_key.items()):
            cp = self.run.counterparty(bookings[-1])
            recent = -sum(b.amount_cents for b in bookings if self.within(b))
            total = -sum(b.amount_cents for b in bookings)
            result.append(Finding(
                key=f"{self.kind}:{key}", kind=self.kind,
                title=f"{self.name(cp)}: Mahnung/Inkasso/Rücklastschrift, {len(bookings)}x in 24 Monaten "
                      f"({self.money(total)})",
                detail=(f"Zuletzt {self.date(bookings[-1].booking_date)} über {self.money(bookings[-1].amount_cents)}; "
                        f"davon in den letzten 12 Monaten {self.money(recent)}."),
                annual_effect_cents=recent, confidence=self.CONFIDENCE,
                action="Ist die Forderung erledigt? Wenn nein: welche Rechnung ist offen?",
                booking_ids=self.newest_first(bookings), counterparty=cp.name,
                alt_keys=self.counterparty_alt_keys(self.kind, cp)))
        return result

    def _hit(self, b: Booking) -> bool:
        role = self.category(b).role
        if role == "inkasso":
            return True
        if role in self.OTHER_DETECTOR_ROLES:
            return False
        return bool(self.PATTERN.search(b.purpose) or self.PATTERN.search(b.booking_text))
