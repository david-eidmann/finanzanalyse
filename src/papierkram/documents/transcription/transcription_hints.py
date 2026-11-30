"""What the caller already believes about a document (file name, the Akte it came from, Gunnar's
note). Hints are hints: the model is told that the paper wins where they disagree; the local
transcriber takes them as they are, since it reads no metadata from the paper."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class TranscriptionHints:
    date: date | None = None
    title: str | None = None
    sender: str | None = None
    tags: tuple[str, ...] = ()
    note: str | None = None

    def is_empty(self) -> bool:
        return not (self.date or self.title or self.sender or self.tags or self.note)
