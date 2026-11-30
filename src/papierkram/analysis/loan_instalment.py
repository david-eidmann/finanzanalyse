"""One loan instalment as the loan account states it (table loan_payment of banking)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class LoanInstalment:
    booking_id: int
    account_id: int
    booking_date: dt.date
    amount_cents: int                 # positive
    principal_cents: int | None
    interest_cents: int | None
