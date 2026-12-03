"""Read access of the analysis to the bookings. The only place of this module with SQL on the
banking tables bank_transaction and loan_payment (banking offers no read API for them yet, see
docs/analysis.md); accounts, balances and coverage come from banking's own classes."""
from __future__ import annotations

import datetime as dt

from ..banking.repository import BankingRepository
from ..banking.status_service import StatusService
from ..db.database import Database
from .account_coverage import AccountCoverage
from .booking import Booking
from .loan_instalment import LoanInstalment


class Ledger:
    def __init__(self, db: Database):
        self.db = db
        self._banking = BankingRepository(db)

    def bookings(self) -> list[Booking]:
        """every booking of every account, oldest first"""
        rows = self.db.query(
            "SELECT t.id, t.account_id, a.kind AS account_kind, t.booking_date, t.amount_cents, t.booking_text, "
            "t.purpose, t.counterparty_name, t.counterparty_iban, t.creditor_id, t.mandate_reference, "
            "t.transfer_account_id, o.kind AS transfer_account_kind "
            "FROM bank_transaction t JOIN account a ON a.id = t.account_id "
            "LEFT JOIN account o ON o.id = t.transfer_account_id ORDER BY t.booking_date, t.id")
        return [self._booking(r) for r in rows]

    @staticmethod
    def _booking(r) -> Booking:
        return Booking(
            id=r["id"], account_id=r["account_id"], account_kind=r["account_kind"],
            booking_date=dt.date.fromisoformat(r["booking_date"]), amount_cents=r["amount_cents"],
            booking_text=r["booking_text"] or "", purpose=r["purpose"] or "",
            counterparty_name=(r["counterparty_name"] or "").strip(),
            counterparty_iban=(r["counterparty_iban"] or "").replace(" ", "").upper() or None,
            creditor_id=(r["creditor_id"] or "").replace(" ", "").upper() or None,
            mandate_reference=(r["mandate_reference"] or "").strip() or None,
            transfer_account_id=r["transfer_account_id"], transfer_account_kind=r["transfer_account_kind"])

    def loan_instalments(self) -> list[LoanInstalment]:
        """what the loan accounts state about their instalments (loan_payment), oldest first"""
        rows = self.db.query(
            "SELECT l.transaction_id, t.account_id, t.booking_date, t.amount_cents, l.principal_cents, "
            "l.interest_cents FROM loan_payment l JOIN bank_transaction t ON t.id = l.transaction_id "
            "ORDER BY t.booking_date, t.id")
        return [LoanInstalment(r["transaction_id"], r["account_id"], dt.date.fromisoformat(r["booking_date"]),
                               abs(r["amount_cents"]), r["principal_cents"], r["interest_cents"]) for r in rows]

    def coverage(self) -> list[AccountCoverage]:
        """per bank account (depots excluded): what period the imported files cover"""
        accounts = {a["id"]: a for a in self._banking.accounts()}
        result = []
        for status in StatusService(self.db).accounts():
            cov = status.coverage
            result.append(AccountCoverage(
                account_id=status.account_id, kind=accounts[status.account_id]["kind"], label=status.label,
                bookings=status.bookings,
                first_booking=self._date(status.first_booking), last_booking=self._date(status.last_booking),
                complete=self._spans(cov.get("complete")), debits_only=self._spans(cov.get("filtered_only")),
                uncovered=self._spans(cov.get("uncovered")), balance=self._latest_balance(status.account_id),
                closed_on=self._date(status.closed_on)))
        return result

    def _latest_balance(self, account_id: int) -> tuple[dt.date, int] | None:
        """the latest known balance, carried forward by the bookings after it: (day, cents)"""
        balances = self._banking.balances(account_id)
        if not balances:
            return None
        last = balances[-1]
        after = self.db.query_one(
            "SELECT coalesce(sum(amount_cents), 0) AS total, max(booking_date) AS last FROM bank_transaction "
            "WHERE account_id = ? AND booking_date > ?", (account_id, last["balance_date"]))
        day = max(last["balance_date"], after["last"] or last["balance_date"])
        return dt.date.fromisoformat(day), last["balance_cents"] + after["total"]

    @classmethod
    def _spans(cls, spans) -> tuple:
        return tuple((cls._date(a), cls._date(b)) for a, b in spans or ())

    @staticmethod
    def _date(text: str | None) -> dt.date | None:
        return dt.date.fromisoformat(text) if text else None
