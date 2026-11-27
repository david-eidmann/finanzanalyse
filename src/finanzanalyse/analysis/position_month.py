"""The money flows of one calendar month in the economic view of the financial position
(docs/analysis.md, "Finanzlage"). All amounts are positive cents unless stated."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class PositionMonth:
    month: str                                   # 'YYYY-MM'
    income: Counter = field(default_factory=Counter)       # part (role) -> cents: income kind net, unclear credits
    income_tops: Counter = field(default_factory=Counter)  # category top -> cents, the same money as income
    spending: Counter = field(default_factory=Counter)     # category top -> cents, refunds netted, unclear debits
    unclear_income_cents: int = 0                # unclear credits (counted as income by sign)
    unclear_spending_cents: int = 0              # unclear debits (counted as spending by sign)
    fixed_cents: int = 0                         # fixed expense categories without loan interest
    building_cents: int = 0                      # the part of spending in role hausbau, refunds netted
    interest_cents: int = 0                    # loan interest (role darlehen_zins), any account
    loan_interest_cents: int = 0                 # the part of it booked on loan accounts
    instalment_cents: int = 0                    # loan instalments paid from non-loan accounts (darlehen_rate)
    loan_received_cents: int = 0                 # credits on the loan accounts (instalments, special repayments)
    invested_cents: int = 0                      # securities bought minus sold (role sparen)
    outside_cents: int = 0                       # net transfers to own accounts outside the imported data
    loan_covered: bool = False                   # every loan account covers this month completely

    @property
    def income_cents(self) -> int:
        return sum(self.income.values())

    @property
    def spending_cents(self) -> int:
        return sum(self.spending.values())

    @property
    def principal_cents(self) -> int | None:
        """instalments received by the loan accounts minus the interest booked there; None when a loan
        account does not cover the month"""
        if not self.loan_covered:
            return None
        return self.loan_received_cents - self.loan_interest_cents

    @property
    def unsplit_instalment_cents(self) -> int:
        """the instalment of a month whose split into interest and principal is unknown"""
        return 0 if self.loan_covered else self.instalment_cents

    def to_dict(self) -> dict:
        return {"month": self.month, "income_cents": self.income_cents, "spending_cents": self.spending_cents,
                "principal_cents": self.principal_cents or 0, "invested_cents": self.invested_cents}
