"""How alike two transcripts are (PaperText), each 0.0 .. 1.0:
- words: Dice coefficient of the word multisets, 2 * |A and B| / (|A| + |B|) - a misread character
  costs one word, a stamp line a few, line breaks nothing;
- numbers: Jaccard of the number sets, |A and B| / |A or B| (both without numbers: 1.0) - another
  invoice number, date or amount of a look-alike letter shows here even when the words agree."""
from __future__ import annotations

from .paper_text import PaperText


class TextSimilarity:
    @staticmethod
    def words(a: PaperText, b: PaperText) -> float:
        total = sum(a.words.values()) + sum(b.words.values())
        if not total:
            return 0.0
        return 2 * sum((a.words & b.words).values()) / total

    @staticmethod
    def numbers(a: PaperText, b: PaperText) -> float:
        union = a.numbers | b.numbers
        if not union:
            return 1.0
        return len(a.numbers & b.numbers) / len(union)
