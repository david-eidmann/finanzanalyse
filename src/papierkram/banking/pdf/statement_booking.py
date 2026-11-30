"""One booking block of a statement: the date line with the amount and the purpose lines below."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class StatementBooking:
    number: int                         # block number in the statement, 1 = first
    page: int                           # page of the date line
    booking_date: datetime.date
    amount_cents: int
    booking_text: str                   # 'Kartenzahlung', 'Basislastschrift', ...
    purpose_lines: tuple[str, ...]      # as printed (line breaks of the PDF, stray spaces included)
    raw: str                            # the block as printed, one line per printed line
    value_date: datetime.date | None = None
    value_date_raw: str | None = None   # a printed value date that is no date ('30.02.2024')
    counterparty_name: str | None = None
    creditor_id: str | None = None

    @property
    def purpose(self) -> str:
        """the purpose lines in one line (a line break becomes a space)"""
        return " ".join(self.purpose_lines)
