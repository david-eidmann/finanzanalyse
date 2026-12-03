"""Recomputes everything banking derives from the stored bookings, for an existing database without
re-importing ('papierkram booking derive'): Gunnar's decisions and closing days (state.toml) applied,
transfers between own accounts linked, loan_payment rebuilt. The import does the same for the accounts it touches."""
from __future__ import annotations

from ..core.data_dir import DataDir
from ..db.database import Database
from .account_closings import AccountClosings
from .booking_decisions import BookingDecisions
from .decision_applier import ApplyResult, DecisionApplier
from .loan_derive_result import LoanDeriveResult
from .loan_payment_deriver import LoanPaymentDeriver
from .repository import BankingRepository
from .transfer_linker import TransferLinker


class DerivedTables:
    def __init__(self, db: Database, data_dir: DataDir):
        self.db = db
        self.decisions = BookingDecisions.for_data_dir(data_dir)
        self.closings = AccountClosings.for_data_dir(data_dir)

    def rebuild(self) -> tuple[ApplyResult, int, LoanDeriveResult]:
        """(decisions applied, transfers newly linked, loan figures); one transaction"""
        with self.db.transaction():
            applied = DecisionApplier(self.db).apply(self.decisions.all())
            self.closings.apply(BankingRepository(self.db))
            linked = TransferLinker(self.db).link()
            loans = LoanPaymentDeriver(self.db).rebuild()
        return applied, linked, loans
