"""One printed line of a PDF page: the words that share a baseline, left to right."""
from __future__ import annotations

import dataclasses

from .pdf_word import PdfWord


@dataclasses.dataclass(frozen=True)
class PdfLine:
    page: int                      # 1 = first page
    top: float
    words: tuple[PdfWord, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return self.words[0].x0

    def left_of(self, x: float) -> "PdfLine | None":
        """the words that end left of x (None if there are none)"""
        words = tuple(w for w in self.words if w.x1 <= x)
        return PdfLine(self.page, self.top, words) if words else None

    def right_of(self, x: float) -> tuple[PdfWord, ...]:
        """the words that end right of x"""
        return tuple(w for w in self.words if w.x1 > x)
