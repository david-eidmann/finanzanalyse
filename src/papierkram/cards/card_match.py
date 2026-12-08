"""One card found in a text: why (German reason), how sure (stark/schwach), the text that matched, and whether
the same words also matched another card (mehrdeutig: two persons of the same name)."""
from __future__ import annotations

import dataclasses

from .card import Card


@dataclasses.dataclass
class CardMatch:
    STRONG = "stark"
    WEAK = "schwach"

    card: Card
    reason: str          # 'Vorname Nachname', 'alte IBAN', 'Kontonummer mit BLZ', …
    strength: str        # STRONG | WEAK
    found: str           # the matched words as the card spells them (an IBAN compact)
    ambiguous: bool = False

    def as_json(self) -> dict:
        return {"kuerzel": self.card.key, "art": self.card.kind, "karte": self.card.title(), "grund": self.reason,
                "staerke": self.strength, "fund": self.found, "mehrdeutig": self.ambiguous}
