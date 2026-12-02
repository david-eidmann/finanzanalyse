"""What Gunnar (or the way in) fixes for a document regardless of the transcription: Akten, tags,
document date, title - and, for a document of a scan stack, its chunk label (bereich, bereich_text,
bereich_offen: where the paper lies) and the scan note (scan_hinweis). Applied after the fingerprints
were taken from the model values, so they count as hand-set and a re-transcription keeps them
(design section 2). Texts are trimmed; bereich_offen never comes with a bereich or bereich_text."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .intake_error import IntakeError


@dataclass(frozen=True)
class IntakePresets:
    akten: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    datum: dt.date | None = None
    titel: str | None = None
    bereich: str = ""
    bereich_text: str = ""
    bereich_offen: bool = False
    scan_hinweis: str = ""

    def __post_init__(self):
        for key in ("bereich", "bereich_text", "scan_hinweis"):
            object.__setattr__(self, key, (getattr(self, key) or "").strip())
        if self.bereich_offen and (self.bereich or self.bereich_text):
            raise IntakeError(f"Bereich {self.bereich!r} und zugleich offen - offen heißt: noch kein Trennzettel")

    def is_empty(self) -> bool:
        return not (self.akten or self.tags or self.datum or self.titel or self.bereich or self.bereich_text
                    or self.bereich_offen or self.scan_hinweis)
