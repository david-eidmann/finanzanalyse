"""Builds the status of every bank account (depots belong to the depot module and are left out)."""
from __future__ import annotations

from ..db.database import Database
from .account_status import AccountStatus
from .gap_finder import GapFinder
from .reconciler import Reconciler
from .repository import BankingRepository


class StatusService:
    SKIPPED_KINDS = ("depot",)

    def __init__(self, db: Database):
        self.repo = BankingRepository(db)
        self.reconciler = Reconciler()

    def accounts(self) -> list[AccountStatus]:
        return [self.account(row) for row in self.repo.accounts() if row["kind"] not in self.SKIPPED_KINDS]

    def account(self, row) -> AccountStatus:
        account_id = row["id"]
        summary = self.repo.booking_summary(account_id)
        files = self.repo.files(account_id)
        daily = self.repo.daily_sums(account_id)
        matches = self.repo.match_counts(account_id)
        statements = [(f["statement_year"], f["statement_no"]) for f in files if f["statement_no"] is not None]
        return AccountStatus(
            account_id=account_id, label=f"{row['name']} {row['bank']} {row['account_number']}", iban=row["iban"],
            other_ibans=[i for i in self.repo.ibans(account_id) if i != row["iban"]],
            bookings=summary["n"], first_booking=summary["first"], last_booking=summary["last"],
            files=len(files), last_import=max((f["imported_at"] for f in files), default=None),
            overlap_rows=matches.get("same_text", 0) + matches.get("same_amount", 0),
            overlap_text_differs=matches.get("same_amount", 0), transfers=summary["transfers"],
            coverage=GapFinder.coverage(files),
            months_without_bookings=GapFinder.months_without_bookings(d["booking_date"] for d in daily),
            missing_statements=GapFinder.missing_statements(statements),
            reconciliation=self.reconciler.reconcile(self.repo.balances(account_id), daily),
            unconfirmed=self._unconfirmed(account_id))

    def _unconfirmed(self, account_id: int) -> list[dict]:
        """one entry per booking that an export covering its day does not list"""
        found: dict[int, dict] = {}
        for row in self.repo.unconfirmed(account_id):
            entry = found.setdefault(row["transaction_id"], {
                "transaction_id": row["transaction_id"], "booking_date": row["booking_date"],
                "amount_cents": row["amount_cents"], "missing_in": []})
            entry["missing_in"].append(row["original_name"])
        return list(found.values())
