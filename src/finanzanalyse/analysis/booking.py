"""One bank booking as the analysis sees it: the fields of bank_transaction that carry meaning,
plus the kind of its account and - for a transfer between own accounts - of the other account."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Booking:
    id: int
    account_id: int
    account_kind: str                      # giro | loan | clearing | savings | credit_card | other
    booking_date: dt.date
    amount_cents: int                      # negative = debit
    booking_text: str = ""                 # e.g. FOLGELASTSCHRIFT
    purpose: str = ""
    counterparty_name: str = ""            # empty when the bank names none
    counterparty_iban: str | None = None   # upper case, no blanks; not always a real IBAN
    creditor_id: str | None = None
    mandate_reference: str | None = None
    transfer_account_id: int | None = None     # set by banking: the other side is an own account
    transfer_account_kind: str | None = None   # kind of that account

    @property
    def is_debit(self) -> bool:
        return self.amount_cents < 0

    @property
    def is_own_transfer(self) -> bool:
        return self.transfer_account_id is not None

    def carries(self, mandate: str | None) -> bool:
        """whether the booking bears this SEPA mandate (never true for no mandate)"""
        return mandate is not None and self.mandate_reference == mandate

    @property
    def month(self) -> str:
        return self.booking_date.strftime("%Y-%m")
