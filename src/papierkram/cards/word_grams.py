"""The word sequences of a text by length, built on first use: has(('hans', 'muster')) is a whole-word phrase
lookup (CardSearch)."""
from __future__ import annotations


class WordGrams:
    def __init__(self, words: tuple[str, ...]):
        self.words = words
        self._by_length: dict[int, set[tuple[str, ...]]] = {}

    def has(self, sequence: tuple[str, ...]) -> bool:
        n = len(sequence)
        if n not in self._by_length:
            self._by_length[n] = {self.words[i:i + n] for i in range(len(self.words) - n + 1)}
        return sequence in self._by_length[n]
