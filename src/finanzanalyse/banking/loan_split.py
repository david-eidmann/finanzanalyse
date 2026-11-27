"""Interest and principal of one loan instalment and how each was obtained (a row of loan_payment)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class LoanSplit:
    TEXT, INTEREST_BOOKING, DIFFERENCE = "text", "interest_booking", "difference"

    transaction_id: int
    period_start: str | None
    period_end: str | None
    principal_cents: int | None
    interest_cents: int | None
    principal_source: str | None
    interest_source: str | None
    interest_transaction_id: int | None = None
