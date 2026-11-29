"""The transcript of a document reduced to what the matcher compares: page markers and the filler of
an empty page dropped, folded (TextFolding.key); the words as a multiset, the numbers as a set, the
words of the first HEAD_LINES lines (where letterhead, addressee and the kind of paper stand), the
letters and digits run together (flat) to look a reference value up in the text, and the page count
the markers name (None for a transcript without markers and text).

A number is a run of digits with inner separators ('01.10.2026', '1.234,56', '0800', '123/456'),
with at least NUMBER_DIGITS digits - full dates and small amounts count, so two papers of one day that
differ only in an order number, a date or '39,99' against '34,99' differ here. Line breaks, spacing and
markdown of the transcript do not matter."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from ...core.text_folding import TextFolding
from ..transcription.local_text_extractor import LocalTextExtractor
from ..transcription.page_markers import PageMarkers


@dataclass(frozen=True)
class PaperText:
    NUMBER_DIGITS = 2
    HEAD_LINES = 12
    _WORD = re.compile(r"[^\W_]+")
    _NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")

    words: Counter
    numbers: frozenset[str]
    head: frozenset[str]
    flat: str
    pages: int | None

    @classmethod
    def of(cls, transcript: str) -> "PaperText":
        raw = transcript or ""
        text = PageMarkers.PATTERN.sub(" ", raw).replace(LocalTextExtractor.EMPTY_PAGE, " ")
        words = cls._WORD.findall(TextFolding.key(text))
        numbers = frozenset(n for n in cls._NUMBER.findall(text) if sum(ch.isdigit() for ch in n) >= cls.NUMBER_DIGITS)
        head_lines = [line for line in text.splitlines() if cls._WORD.search(line)][:cls.HEAD_LINES]
        head = frozenset(cls._WORD.findall(TextFolding.key("\n".join(head_lines))))
        found = PageMarkers.found(raw)
        pages = max(found) if found else (1 if words else None)
        return cls(Counter(words), numbers, head, "".join(words), pages)

    @property
    def word_count(self) -> int:
        return sum(self.words.values())

    def contains(self, reference_key: str) -> bool:
        return bool(reference_key) and reference_key in self.flat
