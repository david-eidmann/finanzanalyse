"""A balance printed on a statement: 'Kontostand am 31.07.2020' (end of that day)."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class StatementBalance:
    balance_date: datetime.date    # the day whose end the balance describes
    cents: int
    printed: str                   # the line as printed, for messages
