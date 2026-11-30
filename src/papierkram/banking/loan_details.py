"""What a loan installment states in its purpose text."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class LoanDetails:
    period_start: datetime.date | None = None
    period_end: datetime.date | None = None
    principal_cents: int | None = None   # 'Tilgung 1.489,84'
    interest_cents: int | None = None    # 'Zinsen 44,92'
    balance_cents: int | None = None     # 'Saldo: 127.155,39-' (signed: a loan balance is negative)
