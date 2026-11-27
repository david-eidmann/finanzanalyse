"""Who a file belongs to, as far as the file says: bank, account number, IBAN, kind."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class AccountIdentity:
    KIND_NAMES = {"giro": "Girokonto", "loan": "Darlehen", "clearing": "Verrechnungskonto",
                  "savings": "Sparkonto", "depot": "Depot", "credit_card": "Kreditkarte", "other": "Konto"}

    bank: str                 # 'Sparkasse', 'Consorsbank'
    account_number: str       # without leading zeros
    kind: str                 # account.kind
    iban: str | None = None
    owner: str | None = None
    # False: the file shows no sign of another kind, which proves nothing (a loan account's export
    # without an installment looks like a giro account) - an existing account keeps its kind
    kind_is_certain: bool = True

    @property
    def storage_key(self) -> str:
        """folder below daten/bank: '<bank>/<number>', lower case, no spaces"""
        return f"{self.bank.lower().replace(' ', '_')}/{self.account_number}"

    @property
    def default_name(self) -> str:
        return self.KIND_NAMES[self.kind]

    def label(self) -> str:
        return f"{self.default_name} {self.bank} {self.account_number}"
