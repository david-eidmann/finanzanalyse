"""A premium as stated in a document ([[beitrag]] in akte.toml)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Premium:
    valid_from: dt.date
    amount_cents: int                  # per payment interval, positive
    interval_months: int
    set_on: dt.date | None = None      # date of the document that set it (a later one supersedes)
    source_document: str | None = None # quelle as written: stored or original name of an archived document of the Akte
    note: str | None = None

    def __post_init__(self):
        if isinstance(self.amount_cents, bool) or not isinstance(self.amount_cents, int) or self.amount_cents <= 0:
            raise ValueError(f"amount_cents must be a positive int, got {self.amount_cents!r}")

    @property
    def annual_cents(self) -> int:
        return self.amount_cents * 12 // self.interval_months
