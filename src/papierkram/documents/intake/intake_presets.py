"""What Gunnar (or the way in) fixes for a document regardless of the transcription: Akten, tags,
document date, title. Applied after the fingerprints were taken from the model values, so they
count as hand-set and a re-transcription keeps them (design section 2)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class IntakePresets:
    akten: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    datum: dt.date | None = None
    titel: str | None = None

    def is_empty(self) -> bool:
        return not (self.akten or self.tags or self.datum or self.titel)
