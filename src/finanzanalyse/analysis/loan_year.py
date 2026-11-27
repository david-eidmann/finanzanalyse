"""One calendar year of a loan account: what the account received and the interest booked there."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LoanYear:
    year: int
    months: int                  # months of the year the loan account covers completely
    received_cents: int          # credits on the loan account
    interest_cents: int

    @property
    def principal_cents(self) -> int:
        return self.received_cents - self.interest_cents

    @property
    def interest_share(self) -> float | None:
        return self.interest_cents / self.received_cents if self.received_cents > 0 else None

    def to_dict(self) -> dict:
        return {"year": self.year, "months": self.months, "interest_cents": self.interest_cents,
                "principal_cents": self.principal_cents,
                "interest_share": None if self.interest_share is None else round(self.interest_share, 4)}
