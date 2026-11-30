"""A run of pages of one document, first..last (1-based, both included) - what one API call of a
document transcribed in parts writes down."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageRange:
    first: int
    last: int

    def __post_init__(self):
        if not 1 <= self.first <= self.last:
            raise ValueError(f"page range {self.first}-{self.last}")

    @property
    def count(self) -> int:
        return self.last - self.first + 1

    def numbers(self) -> range:
        return range(self.first, self.last + 1)

    def label(self) -> str:
        """'Seiten 27-52' / 'Seite 3' (German, for messages)"""
        return f"Seite {self.first}" if self.first == self.last else f"Seiten {self.first}-{self.last}"
