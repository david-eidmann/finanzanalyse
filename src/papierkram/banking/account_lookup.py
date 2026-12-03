"""Finds the account Gunnar names on the command line: by account number (as 'papierkram status' shows it,
leading zeros do not matter) or by an IBAN it ever had; '--bank' picks one of several banks."""
from __future__ import annotations

import sqlite3

from .account_error import AccountError
from .iban import Iban
from .repository import BankingRepository


class AccountLookup:
    def __init__(self, repo: BankingRepository):
        self.repo = repo

    def find(self, reference: str, bank: str | None = None) -> sqlite3.Row:
        text = (reference or "").strip()
        compact = text.replace(" ", "")
        if compact.isdigit():
            found = self.repo.accounts_by_number(compact.lstrip("0") or "0")
        else:
            owner = self.repo.iban_owner(Iban.normalize(text) or "")
            found = [self.repo.account(owner)] if owner is not None else []
        if bank:
            found = [r for r in found if r["bank"].casefold() == bank.strip().casefold()]
        if not found:
            raise AccountError(f"kein Konto {text!r}" + (f" bei {bank}" if bank else "") + " bekannt - Gunnar, "
                               "die Kontonummer steht in 'papierkram status' (oder die IBAN angeben)")
        if len(found) > 1:
            banks = ", ".join(r["bank"] for r in found)
            raise AccountError(f"Konto {text!r} gibt es bei mehreren Banken ({banks}) - mit --bank <Bank> auswählen")
        return found[0]

    @staticmethod
    def label(row: sqlite3.Row) -> str:
        """'Girokonto Sparkasse 4711', as 'papierkram status' names the account"""
        return f"{row['name']} {row['bank']} {row['account_number']}"
