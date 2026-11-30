"""Marks bookings between Gunnar's own accounts (bank_transaction.transfer_account_id), so that
analyses do not count them as income or spending. A counterparty is an own account if its IBAN is
one the account was ever known by (account_iban), or - for IBANs no file of that account named,
such as the loan's IBAN before the Sparkasse merger - a valid German IBAN with the account's
number and a bank code under which any account of the same bank is known. Some bookings name the
counterparty only by account number (loan payout: number plus bank code in the BIC column, or the
bare number); such a number counts if it is an own account at that bank code, or - without bank
code - an own account of the same bank as the booking's account."""
from __future__ import annotations

from ..db.database import Database
from .iban import Iban


class TransferLinker:
    def __init__(self, db: Database):
        self.db = db

    def link(self) -> int:
        """sets transfer_account_id where it is still empty; returns how many bookings were linked"""
        exact, by_number = self._own_accounts()
        same_bank = {(a["bank"], a["account_number"]): a["id"] for a in self.db.query("SELECT * FROM account")}
        rows = self.db.query("SELECT t.id, t.account_id, t.counterparty_iban, t.counterparty_bic, a.bank "
                             "FROM bank_transaction t JOIN account a ON a.id = t.account_id "
                             "WHERE t.transfer_account_id IS NULL AND t.counterparty_iban IS NOT NULL")
        linked = 0
        for row in rows:
            iban = Iban.normalize(row["counterparty_iban"])
            target = exact.get(iban)
            if target is None and Iban.german_account_number(iban) is not None:
                target = by_number.get((Iban.german_bank_code(iban), Iban.german_account_number(iban)))
            if target is None and iban.isdigit():
                number, code = iban.lstrip("0") or "0", (row["counterparty_bic"] or "").strip()
                if code.isdigit() and len(code) == 8:
                    target = by_number.get((code, number))
                else:
                    target = same_bank.get((row["bank"], number))
            if target is not None and target != row["account_id"]:
                self.db.execute("UPDATE bank_transaction SET transfer_account_id = ? WHERE id = ?", (target, row["id"]))
                linked += 1
        return linked

    def _own_accounts(self) -> tuple[dict[str, int], dict[tuple[str, str], int]]:
        rows = self.db.query("SELECT ai.iban, a.id, a.bank, a.account_number FROM account_iban ai "
                             "JOIN account a ON a.id = ai.account_id")
        exact = {r["iban"]: r["id"] for r in rows}
        bank_codes: dict[str, set[str]] = {}
        for r in rows:
            if Iban.german_account_number(r["iban"]) is not None:
                bank_codes.setdefault(r["bank"], set()).add(Iban.german_bank_code(r["iban"]))
        accounts = self.db.query("SELECT id, bank, account_number FROM account")
        by_number = {(code, a["account_number"]): a["id"]
                     for a in accounts for code in bank_codes.get(a["bank"], ())}
        return exact, by_number
