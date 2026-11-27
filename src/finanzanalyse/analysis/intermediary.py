"""A payment service or intermediary (PayPal, Amazon, SumUp, a card acquirer ...) that stands between
Gunnar and the actual merchant; it knows how it is recognised and where the merchant can be read.
The entries come from intermediaries.toml (IntermediaryCatalog)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .booking import Booking
from .merchant_match import MerchantMatch


@dataclass(frozen=True)
class Intermediary:
    key: str                                           # 'paypal': via:paypal:<merchant>, int:paypal
    label: str                                         # 'PayPal' (Counterparty.via)
    name_pattern: re.Pattern | None = None             # on the counterparty name
    creditor_ids: frozenset[str] = frozenset()
    booking_text_pattern: re.Pattern | None = None     # additionally required on the booking text
    name_merchant: tuple[re.Pattern, ...] = ()         # group 'merchant' on the counterparty name
    purpose_merchant: tuple[re.Pattern, ...] = ()      # group 'merchant' on the purpose
    services: tuple[tuple[re.Pattern, str, str], ...] = ()   # (pattern on purpose, merchant, display name)
    fallback: tuple[str, str] | None = None            # (merchant, display name) when nothing else matches
    unresolved_name: str = ""

    def recognises(self, booking: Booking) -> bool:
        if self.booking_text_pattern is not None and not self.booking_text_pattern.search(booking.booking_text):
            return False
        if booking.creditor_id and booking.creditor_id in self.creditor_ids:
            return True
        return bool(self.name_pattern is not None and booking.counterparty_name
                    and self.name_pattern.search(booking.counterparty_name))

    def recognition(self, booking: Booking) -> str:
        """German: which fact identified this intermediary (for explain)"""
        if booking.creditor_id and booking.creditor_id in self.creditor_ids:
            return f"Gläubiger-ID {booking.creditor_id}"
        return f"Name '{booking.counterparty_name}'"

    def merchant(self, booking: Booking) -> MerchantMatch | None:
        """the merchant behind this intermediary, or None when the booking does not name one"""
        for pattern, merchant, name in self.services:
            if pattern.search(booking.purpose):
                return MerchantMatch(merchant, "Dienst im Verwendungszweck", name)
        found = self._first(self.name_merchant, booking.counterparty_name)
        if found:
            return MerchantMatch(found, "Name")
        found = self._first(self.purpose_merchant, booking.purpose)
        if found:
            return MerchantMatch(found, "Verwendungszweck")
        if self.fallback is not None:
            return MerchantMatch(self.fallback[0], "Vorgabe", self.fallback[1])
        return None

    @staticmethod
    def _first(patterns: tuple[re.Pattern, ...], text: str) -> str | None:
        for pattern in patterns:
            m = pattern.search(text or "")
            if m:
                merchant = m.group("merchant").strip(" ,;/-").lstrip(". ")
                if re.search(r"[^\W\d_]", merchant):     # at least one letter
                    return merchant
        return None
