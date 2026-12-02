"""The chunk (Bereich) of one document: the separator's kuerzel and text, or open (no separator yet)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChunkLabel:
    code: str = ""                  # kuerzel, e.g. "V1"
    text: str = ""                  # e.g. "Vogler Ordner"
    separator: str = ""             # page hash of the separator ("" when open)
    separator_ref: str = ""         # '10.2'

    @property
    def open(self) -> bool:
        return not self.separator
