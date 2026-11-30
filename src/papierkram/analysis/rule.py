"""One rule of regeln/regeln.toml: a category and conditions that must all match (AND).

Patterns are case-insensitive regular expressions searched anywhere in the text; creditor id, IBAN
and mandate compare exactly (upper case, no blanks for the first two)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.money import Money
from .booking import Booking
from .category import Category
from .counterparty import Counterparty


@dataclass(frozen=True)
class Rule:
    name: str
    category: Category
    position: int                              # 1-based place in regeln.toml: the first match wins
    counterparty_pattern: str | None = None    # resolved name or raw name of the counterparty
    via_pattern: str | None = None             # Counterparty.via (PayPal, Kartenzahlung ...)
    purpose_pattern: str | None = None
    booking_text_pattern: str | None = None
    creditor_id: str | None = None
    counterparty_iban: str | None = None
    mandate_reference: str | None = None
    direction: str | None = None               # debit | credit
    account_kind: str | None = None            # kind of the booking's account
    own_account_kind: str | None = None        # the other side is an own account of this kind, ANY = any
    amount_min_cents: int | None = None        # on the signed amount
    amount_max_cents: int | None = None
    id: int | None = None                      # category_rule.id once synced
    _regex: dict = field(default_factory=dict, init=False, repr=False, compare=False, hash=False)

    ANY = "any"
    DIRECTIONS = ("debit", "credit")
    PATTERN_FIELDS = ("counterparty_pattern", "via_pattern", "purpose_pattern", "booking_text_pattern")

    def __post_init__(self):
        for name in self.PATTERN_FIELDS:
            text = getattr(self, name)
            if text is not None:
                self._regex[name] = re.compile(text, re.IGNORECASE)  # re.error: the reader checked
        if self.direction is not None and self.direction not in self.DIRECTIONS:
            raise ValueError(f"direction {self.direction!r}")
        if not self.conditions():
            raise ValueError(f"rule {self.name!r} without a condition")

    def matches(self, booking: Booking, counterparty: Counterparty) -> bool:
        b = booking
        if self.direction == "debit" and b.amount_cents >= 0:
            return False
        if self.direction == "credit" and b.amount_cents <= 0:
            return False
        if self.account_kind is not None and b.account_kind != self.account_kind:
            return False
        if self.own_account_kind is not None:
            if not b.is_own_transfer:
                return False
            if self.own_account_kind != self.ANY and b.transfer_account_kind != self.own_account_kind:
                return False
        if self.amount_min_cents is not None and b.amount_cents < self.amount_min_cents:
            return False
        if self.amount_max_cents is not None and b.amount_cents > self.amount_max_cents:
            return False
        if self.creditor_id is not None and b.creditor_id != self.creditor_id:
            return False
        if self.counterparty_iban is not None and b.counterparty_iban != self.counterparty_iban:
            return False
        if self.mandate_reference is not None and b.mandate_reference != self.mandate_reference:
            return False
        checks = (("counterparty_pattern", (counterparty.name, b.counterparty_name)),
                  ("via_pattern", (counterparty.via or "",)),
                  ("purpose_pattern", (b.purpose,)),
                  ("booking_text_pattern", (b.booking_text,)))
        for name, texts in checks:
            regex = self._regex.get(name)
            if regex is not None and not any(regex.search(t or "") for t in texts):
                return False
        return True

    def conditions(self) -> list[str]:
        """German descriptions of the conditions, in the order of regeln.toml's keys"""
        lines = []
        if self.counterparty_pattern is not None:
            lines.append(f"Gegenpartei passt auf /{self.counterparty_pattern}/")
        if self.via_pattern is not None:
            lines.append(f"bezahlt über (Zahlungsdienst) passt auf /{self.via_pattern}/")
        if self.purpose_pattern is not None:
            lines.append(f"Verwendungszweck passt auf /{self.purpose_pattern}/")
        if self.booking_text_pattern is not None:
            lines.append(f"Buchungstext passt auf /{self.booking_text_pattern}/")
        if self.creditor_id is not None:
            lines.append(f"Gläubiger-ID = {self.creditor_id}")
        if self.counterparty_iban is not None:
            lines.append(f"IBAN der Gegenpartei = {self.counterparty_iban}")
        if self.mandate_reference is not None:
            lines.append(f"Mandatsreferenz = {self.mandate_reference}")
        if self.direction is not None:
            lines.append("Richtung Soll (Abgang)" if self.direction == "debit" else "Richtung Haben (Eingang)")
        if self.account_kind is not None:
            lines.append(f"Konto-Art der Buchung = {self.account_kind}")
        if self.own_account_kind is not None:
            lines.append("Umbuchung mit einem eigenen Konto" + (
                "" if self.own_account_kind == self.ANY else f" der Art {self.own_account_kind}"))
        if self.amount_min_cents is not None:
            lines.append(f"Betrag ab {Money.format(self.amount_min_cents)}")
        if self.amount_max_cents is not None:
            lines.append(f"Betrag bis {Money.format(self.amount_max_cents)}")
        return lines
