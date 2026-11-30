"""A payee name read from the purpose of a booking whose statement has no name field
(PurposePayeeReader)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PurposeName:
    RULES = ("known", "delimiter", "head")

    spelling: str        # the name as it stands (known: the spelling of the named bookings)
    rule: str            # known: a payee of named bookings | delimiter: the layout's separator | head: common head
    reason: str          # German explain line, starting with "Name aus dem Verwendungszweck gelesen"

    def __post_init__(self):
        if self.rule not in self.RULES or not self.spelling.strip():
            raise ValueError(f"PurposeName ungültig: rule={self.rule!r}, spelling={self.spelling!r}")
