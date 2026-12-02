"""One document of the scan plan: its pages (page hashes in reading order) and what the grouping saw.

nr: stable, never reused (ScanPlan.next_nr). missing: page numbers the document lacks (as printed, e.g.
"2"), expected: the expected page count (None = unknown). confidence: hoch|mittel|niedrig. by_hand: a
manual decision made or confirmed it - the grouping never changes it. header_key: the cache key of the
header call (agent FILE fills it; a change of the document clears it so the next run renews the header).
filing: FilingState once filed (None before)."""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..scan_error import ScanError
from .filing_state import FilingState


@dataclass(frozen=True)
class PlanDocument:
    nr: int
    pages: tuple[str, ...]
    title: str = ""
    sender: str = ""
    date: str = ""
    missing: tuple[str, ...] = ()
    expected: int | None = None
    note: str = ""
    confidence: str = "mittel"
    by_hand: bool = False
    header_key: str = ""
    filing: FilingState | None = None

    CONFIDENCES = ("hoch", "mittel", "niedrig")
    KEYS = ("nr", "seiten", "titel", "absender", "datum", "fehlend", "erwartet", "hinweis", "sicherheit",
            "von_hand", "kopf", "ablage")

    def __post_init__(self):
        if self.confidence not in self.CONFIDENCES:
            raise ScanError(f"D{self.nr}: Sicherheit {self.confidence!r} unbekannt")
        if len(set(self.pages)) != len(self.pages):
            raise ScanError(f"D{self.nr}: eine Seite steht zweimal im Dokument")

    @property
    def ref(self) -> str:
        return f"D{self.nr}"

    @property
    def frozen(self) -> bool:
        """the grouping leaves it alone: decided by hand or already filed"""
        return self.by_hand or self.filing is not None

    def changed(self, **changes) -> "PlanDocument":
        """a manual change: by_hand set, the cached header key dropped, a filing marked outdated"""
        filing = self.filing
        if filing is not None:
            filing = replace(filing, current=False)
        return replace(self, by_hand=True, header_key="", filing=filing, **changes)

    def to_dict(self) -> dict:
        return {"nr": self.nr, "seiten": list(self.pages), "titel": self.title, "absender": self.sender,
                "datum": self.date, "fehlend": list(self.missing), "erwartet": self.expected, "hinweis": self.note,
                "sicherheit": self.confidence, "von_hand": self.by_hand, "kopf": self.header_key,
                "ablage": self.filing.to_dict() if self.filing else None}

    @classmethod
    def from_dict(cls, data: dict) -> "PlanDocument":
        if not isinstance(data, dict) or set(data) != set(cls.KEYS):
            raise ScanError(f"stapel.json: Dokument-Eintrag hat nicht die Felder {cls.KEYS}: {sorted(data)!r}")
        expected = data["erwartet"]
        if expected is not None and not isinstance(expected, int):
            raise ScanError(f"stapel.json: D{data['nr']}: 'erwartet' ist keine Zahl")
        return cls(nr=int(data["nr"]), pages=tuple(data["seiten"]), title=str(data["titel"]),
                   sender=str(data["absender"]), date=str(data["datum"]), missing=tuple(map(str, data["fehlend"])),
                   expected=expected, note=str(data["hinweis"]), confidence=str(data["sicherheit"]),
                   by_hand=bool(data["von_hand"]), header_key=str(data["kopf"]),
                   filing=FilingState.from_dict(data["ablage"]) if data["ablage"] is not None else None)
