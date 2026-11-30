"""Everything an importer read from one bank file, before it touches the database."""
from __future__ import annotations

import dataclasses
import datetime

from .account_identity import AccountIdentity
from .loan_details import LoanDetails
from .parsed_balance import ParsedBalance
from .parsed_booking import ParsedBooking


@dataclasses.dataclass
class ParsedFile:
    format: str
    identity: AccountIdentity
    bookings: list[ParsedBooking]
    pending_count: int = 0
    balances: list[ParsedBalance] = dataclasses.field(default_factory=list)
    loan_details: dict[int, LoanDetails] = dataclasses.field(default_factory=dict)  # by booking line
    exported_at: str | None = None
    statement_year: int | None = None
    statement_no: int | None = None
    content_filter: str = "none"          # 'debits_only' for a filtered export
    warnings: list[str] = dataclasses.field(default_factory=list)
    period_start: datetime.date | None = None
    period_end: datetime.date | None = None

    def __post_init__(self):
        if self.bookings:
            days = [b.booking_date for b in self.bookings]
            self.period_start = self.period_start or min(days)
            self.period_end = self.period_end or max(days)

    def file_stem(self) -> str:
        """readable name of the archived copy: '<from>_<to>_<format>'"""
        start = self.period_start.isoformat() if self.period_start else "ohne-zeitraum"
        end = self.period_end.isoformat() if self.period_end else start
        if self.statement_no is not None:
            return f"{self.statement_year}-{self.statement_no:02d}_auszug_{start}_{end}"
        return f"{start}_{end}_{self.format}"
