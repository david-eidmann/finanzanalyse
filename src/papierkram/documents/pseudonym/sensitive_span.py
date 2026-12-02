"""One sensitive string found in a text: [start, end), the placeholder kind, and its rank (lower wins
when two finds overlap at the same start with the same length: a listed term before a pattern)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SensitiveSpan:
    start: int
    end: int
    kind: str
    rank: int

    @property
    def length(self) -> int:
        return self.end - self.start
