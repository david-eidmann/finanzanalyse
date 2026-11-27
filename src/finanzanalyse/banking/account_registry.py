"""Accounts are created on the first import of one of their files and recognised afterwards by
bank and account number (not by IBAN: a bank merger changed the giro IBAN, the number stayed)."""
from __future__ import annotations

import sqlite3

from .account_identity import AccountIdentity
from .bank_file_error import BankFileError
from .parsed_file import ParsedFile
from .repository import BankingRepository


class AccountRegistry:
    def __init__(self, repo: BankingRepository):
        self.repo = repo

    def ensure(self, parsed: ParsedFile) -> tuple[sqlite3.Row, bool]:
        """(account row, created) for the file's account; records the IBAN the file names"""
        identity = parsed.identity
        row = self.repo.account_by_number(identity.bank, identity.account_number)
        created = row is None
        if created:
            account_id = self.repo.insert_account(identity)
        else:
            account_id = row["id"]
            if row["kind"] != identity.kind and identity.kind_is_certain:
                raise BankFileError(
                    f"{identity.bank} {identity.account_number} ist als '{row['kind']}' angelegt, die Datei sieht "
                    f"aber nach '{identity.kind}' aus - Gunnar, bitte prüfen, ob die Datei zum Konto gehört")
        if identity.iban:
            self._note_iban(account_id, identity, parsed)
        return self.repo.account(account_id), created

    def _note_iban(self, account_id: int, identity: AccountIdentity, parsed: ParsedFile) -> None:
        owner = self.repo.iban_owner(identity.iban)
        if owner is not None and owner != account_id:
            other = self.repo.account(owner)
            raise BankFileError(f"IBAN {identity.iban} gehört bereits zu Konto {other['bank']} "
                                f"{other['account_number']}, nicht zu {identity.label()}")
        first = parsed.period_start.isoformat() if parsed.period_start else None
        last = parsed.period_end.isoformat() if parsed.period_end else None
        self.repo.note_iban(account_id, identity.iban, first, last)
