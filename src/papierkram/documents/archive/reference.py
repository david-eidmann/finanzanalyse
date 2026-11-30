"""A reference printed on a document: kind and value ('Kundennummer', 'K-000123')."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reference:
    art: str
    wert: str

    def to_dict(self) -> dict:
        return {"art": self.art, "wert": self.wert}
