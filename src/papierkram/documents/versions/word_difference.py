"""Which words two transcripts do not share (PaperText.words, multisets), after pairing what looks like
a misread: a word only in one and a word only in the other that differ in at most MISREAD_EDITS
characters (one per started 8 letters: 'Kundenserv1ce' = 'Kundenservice') count as the same word.
A word that is mostly digits is never paired - another number is no misread, the number check decides.

What is left tells the kind of difference: words only on one side are a stamp, a handwritten note or
a line the other transcript left out; words on both sides that do not pair are a replacement - another
addressee, another product, 'Zahlungserinnerung' instead of 'Rechnung'."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class WordDifference:
    only_first: tuple[str, ...]
    only_second: tuple[str, ...]

    @property
    def replaced(self) -> bool:
        """both sides keep words the other lacks"""
        return bool(self.only_first and self.only_second)

    @classmethod
    def of(cls, first: Counter, second: Counter) -> "WordDifference":
        a = sorted((first - second).elements())
        b = sorted((second - first).elements())
        left = []
        for word in a:
            match = next((i for i, other in enumerate(b) if cls._misread(word, other)), None)
            if match is None:
                left.append(word)
            else:
                b.pop(match)
        return cls(tuple(left), tuple(b))

    @classmethod
    def _misread(cls, a: str, b: str) -> bool:
        if cls._numeric(a) or cls._numeric(b):
            return False
        limit = max(1, min(len(a), len(b)) // 8)
        return abs(len(a) - len(b)) <= limit and cls._distance(a, b, limit) <= limit

    @staticmethod
    def _numeric(word: str) -> bool:
        return sum(ch.isdigit() for ch in word) * 2 >= len(word)

    @staticmethod
    def _distance(a: str, b: str, limit: int) -> int:
        """Levenshtein distance, stopped early above limit"""
        previous = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            current = [i]
            for j, cb in enumerate(b, 1):
                current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
            if min(current) > limit:
                return limit + 1
            previous = current
        return previous[-1]
