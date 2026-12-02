"""A separator slip's label as set by hand (scan trenner 9.2 V1 "Vogler Ordner"). Without such an entry the
label comes from the reading of the slip (kuerzel, bereich_text)."""
from __future__ import annotations

from dataclasses import dataclass

from ..scan_error import ScanError


@dataclass(frozen=True)
class PlanSeparator:
    page: str                       # page hash of the written side of the slip
    code: str                       # kuerzel, e.g. "V1"
    text: str = ""                  # e.g. "Vogler Ordner"
    by_hand: bool = True

    KEYS = ("seite", "kuerzel", "text", "von_hand")

    def to_dict(self) -> dict:
        return {"seite": self.page, "kuerzel": self.code, "text": self.text, "von_hand": self.by_hand}

    @classmethod
    def from_dict(cls, data: dict) -> "PlanSeparator":
        if not isinstance(data, dict) or set(data) != set(cls.KEYS):
            raise ScanError(f"stapel.json: Trenner-Eintrag hat nicht die Felder {cls.KEYS}: {data!r}")
        return cls(page=str(data["seite"]), code=str(data["kuerzel"]), text=str(data["text"]),
                   by_hand=bool(data["von_hand"]))
