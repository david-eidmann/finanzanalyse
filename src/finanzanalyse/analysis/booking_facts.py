"""What one booking says about its counterparty, before bookings are grouped (BookingClassifier).

Either a fixed identity (own account, security, the bank, an intermediary): key is set and decides
alone. Or the facts of an ordinary payee (creditor id, IBAN, normalised name) that PayeeGrouping
unites across bookings."""
from __future__ import annotations

from dataclasses import dataclass

from .booking import Booking


@dataclass(frozen=True)
class BookingFacts:
    booking: Booking
    reasons: tuple[str, ...]               # German explain lines of the classification
    key: str | None = None                 # fixed identity: decided by this booking alone
    basis: str = ""                        # basis of the fixed identity
    spelling: str = ""                     # raw spelling of the name (fixed: merchant / security / account)
    fixed_name: str | None = None          # display name that does not come from spellings
    via: str | None = None
    resolved: bool = True
    creditor_id: str | None = None         # ordinary payee: usable creditor id
    iban: str | None = None                # ordinary payee: usable IBAN (or account number)
    name: str = ""                         # ordinary payee: normalised name ('' if the bank names none)

    @property
    def fixed(self) -> bool:
        return self.key is not None
