"""How long SQLite's snippet() would take for one document - known before it runs. snippet() scores
every hit in a column against all hits of that column, so its time grows with the square of the hits
per column (measured 2026-11-30: about 10 ns per pair of hits; one word 20,000 times in a transcript =
2 s for one excerpt). It cannot be cut short: SQLite looks at an interrupt or a progress handler only
between two steps of a query, never inside snippet(). So the hits are counted beforehand from the text
columns the search reads anyway, tokenized like the index ('unicode61 remove_diacritics 2': runs of
letters and digits, case and diacritics dropped), every term of the expression on every column."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Iterable

from .fts_expression import FtsExpression


class SnippetCost:
    LIMIT = 10_000_000      # pairs of hits, about 0.1 s for one excerpt; above it the hit gets no excerpt
    _TOKEN = re.compile(r"[^\W_]+")

    def __init__(self, expression: str):
        terms = FtsExpression.terms(expression)
        self.exact = {self._key(word) for word, prefix in terms if not prefix}
        self.prefixes = tuple({self._key(word) for word, prefix in terms if prefix})

    def of(self, columns: Iterable[str | None]) -> int:
        """the pairs of hits snippet() would score for a row with these column texts"""
        total = 0
        for text in columns:
            hits = 0
            for token, count in Counter(self._TOKEN.findall(text or "")).items():
                key = self._key(token)
                hits += count * ((key in self.exact) + sum(key.startswith(p) for p in self.prefixes))
            total += hits * hits
        return total

    def too_high(self, columns: Iterable[str | None]) -> bool:
        return self.of(columns) > self.LIMIT

    @staticmethod
    def _key(word: str) -> str:
        if word.isascii():
            return word.lower()
        return "".join(c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c)).lower()
