"""One sensitive string found in a text: [start, end), the placeholder kind, and its rank (lower wins
when two finds overlap at the same start with the same length: a listed term before a pattern); `same` names
what makes two finds one name for the placeholder: a listed term without wildcard gives its written form, so
every spelling it matches ('Beispielmann', 'BEISPIELMANN', 'Musterstr.') gets one placeholder per call;
empty = the exact string (patterns, wildcard terms: 'Thom*' must not merge 'Thomas' and 'Thomsen')."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SensitiveSpan:
    start: int
    end: int
    kind: str
    rank: int
    same: str = ""

    @property
    def length(self) -> int:
        return self.end - self.start
