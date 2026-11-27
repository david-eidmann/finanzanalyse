"""A dated note of an Akte ([[termin]] in akte.toml): a special cancellation right, another
deadline or a reminder. Deadlines of this kind are recorded, not computed."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class DatedNote:
    KINDS = ("sonderkuendigung", "frist", "hinweis")
    DEADLINE_KINDS = ("sonderkuendigung", "frist")

    date: dt.date
    kind: str
    text: str
    source_document: str | None = None

    def __post_init__(self):
        if self.kind not in self.KINDS:
            raise ValueError(f"kind {self.kind!r}")

    @property
    def is_deadline(self) -> bool:
        return self.kind in self.DEADLINE_KINDS
