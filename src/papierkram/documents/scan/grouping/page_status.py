"""The one final status of a page place: page `index` of document `document` | leer | sichtschutz |
trenner | dublette (of `duplicate_of`) | unklar | entfernt (page `index` of document `document`, which Gunnar
took out of the archive - RemovedDocuments; counted, never a fault, never filed or sent again).
source: who decided (hand | ordnung | lesen | lokal).
rotation: the final rotation (manual > reading > local), clockwise degrees."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageStatus:
    hash: str
    ref: str
    position: int
    status: str
    source: str
    rotation: int = 0
    document: int | None = None
    index: int | None = None            # 1-based position in the document
    duplicate_of: str = ""
    problem: str = ""                   # an invariant violation that made the page 'unklar'

    STATUSES = ("dokument", "leer", "sichtschutz", "trenner", "dublette", "unklar", "entfernt")

    @property
    def label(self) -> str:
        if self.status == "dokument":
            return f"Seite {self.index} von D{self.document}"
        if self.status == "entfernt":
            return f"Seite {self.index} von D{self.document} (von Gunnar entfernt)"
        return self.status
