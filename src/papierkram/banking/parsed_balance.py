"""A balance a file states for the end of a day (export balance, loan 'Saldo', statement balance)."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class ParsedBalance:
    balance_date: datetime.date
    balance_cents: int
    note: str | None = None
    statement_ref: str | None = None
