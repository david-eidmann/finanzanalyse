"""What the grouping or Gunnar decided about one page outside of a document: kind leer | sichtschutz |
trenner | dublette (duplicate_of = the page it repeats) | unklar | inhalt (by hand: the page has content
although a reader called it empty) | "" (only a manual rotation). rotation: always a manual rotation, clockwise
degrees (None = as read); the grouping carries it over into every new plan, also onto its own dispositions. by_hand: Gunnar decided; the grouping never overrides it.
basis: what the grouping's own 'unklar'/'dublette' verdict was based on (VerdictBasis; optional key 'grundlage',
since 2026-12-02 - older plans lack it, such a verdict is asked again once)."""
from __future__ import annotations

from dataclasses import dataclass

from ..scan_error import ScanError


@dataclass(frozen=True)
class PageDisposition:
    page: str
    kind: str = ""
    duplicate_of: str = ""
    rotation: int | None = None
    by_hand: bool = False
    reason: str = ""
    basis: str = ""

    KINDS = ("", "leer", "sichtschutz", "trenner", "dublette", "unklar", "inhalt")
    FINAL = ("leer", "sichtschutz", "trenner", "dublette", "unklar")   # a final status of its own
    ROTATIONS = (None, 0, 90, 180, 270)
    KEYS = ("seite", "art", "dublette_von", "drehung", "von_hand", "grund")
    OPTIONAL = ("grundlage",)

    def __post_init__(self):
        if self.kind not in self.KINDS:
            raise ScanError(f"Seitenentscheidung {self.kind!r} unbekannt (erlaubt: {', '.join(self.KINDS[1:])})")
        if self.rotation not in self.ROTATIONS:
            raise ScanError(f"Drehung {self.rotation!r} ungültig (0, 90, 180 oder 270)")
        if (self.kind == "dublette") != bool(self.duplicate_of):
            raise ScanError(f"Seite {self.page[:12]}: 'dublette' braucht genau die Seite, die sie wiederholt")

    @property
    def empty(self) -> bool:
        return not self.kind and self.rotation is None

    def to_dict(self) -> dict:
        data = {"seite": self.page, "art": self.kind, "dublette_von": self.duplicate_of, "drehung": self.rotation,
                "von_hand": self.by_hand, "grund": self.reason}
        if self.basis:
            data["grundlage"] = self.basis
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "PageDisposition":
        if not isinstance(data, dict) or not set(cls.KEYS) <= set(data) <= set(cls.KEYS + cls.OPTIONAL):
            raise ScanError(f"stapel.json: Seiten-Eintrag hat nicht die Felder {cls.KEYS}: {data!r}")
        return cls(page=str(data["seite"]), kind=str(data["art"]), duplicate_of=str(data["dublette_von"]),
                   rotation=data["drehung"], by_hand=bool(data["von_hand"]), reason=str(data["grund"]),
                   basis=str(data.get("grundlage", "")))
