"""Takes Gunnar's decision on a reported booking ('papierkram booking merge|confirm'): checks it, records it
in state.toml (BookingDecisions, keyed on file rows) and applies it - in one database transaction,
so a refused or failed decision leaves database and state.toml as they were."""
from __future__ import annotations

import datetime

from ..core.data_dir import DataDir
from ..core.money import Money
from ..db.database import Database
from .booking_decision import BookingDecision
from .booking_decision_error import BookingDecisionError
from .booking_decisions import BookingDecisions
from .booking_merger import BookingMerger, MergeOutcome
from .decision_applier import ApplyResult, DecisionApplier
from .repository import BankingRepository


class BookingResolver:
    def __init__(self, db: Database, data_dir: DataDir):
        self.db = db
        self.repo = BankingRepository(db)
        self.decisions = BookingDecisions.for_data_dir(data_dir)
        self.problems: list[str] = []   # older decisions that could not be applied (shown to Gunnar)

    def merge(self, first: int, second: int) -> MergeOutcome:
        with self.db.transaction():
            decision = self._pair_decision(BookingDecision.MERGE, first, second)
            outcome = BookingMerger(self.db).merge(first, second)
            self._record(decision)
        return outcome

    def confirm_real(self, transaction_id: int) -> list[str]:
        """the booking is real although exports covering its day do not list it; returns their names"""
        with self.db.transaction():
            b = self._booking(transaction_id)
            missing = [r for r in self.repo.unconfirmed(b["account_id"]) if r["transaction_id"] == transaction_id]
            if not missing:
                raise BookingDecisionError(f"Buchung {transaction_id} fehlt in keinem Export, der ihren Tag abdeckt - "
                                           "nichts zu bestätigen")
            shas = sorted({self.db.query_one("SELECT sha256 FROM import_file WHERE id = ?",
                                             (r["import_file_id"],))["sha256"] for r in missing})
            self._record(BookingDecision(BookingDecision.REAL, self._account(b), self._rows(b), files=tuple(shas),
                                         note=self._note(b), decided_at=self._now()))
        return sorted({r["original_name"] for r in missing})

    def confirm_distinct(self, first: int, second: int) -> None:
        with self.db.transaction():
            self._record(self._pair_decision(BookingDecision.DISTINCT, first, second))

    # --- helpers ---------------------------------------------------------------------------
    def _pair_decision(self, kind: str, first: int, second: int) -> BookingDecision:
        a, b = self._booking(first), self._booking(second)
        if first == second or a["account_id"] != b["account_id"] or a["amount_cents"] != b["amount_cents"]:
            raise BookingDecisionError(f"Buchungen {first} und {second}: zwei verschiedene Buchungen desselben "
                                       "Kontos mit gleichem Betrag erwartet")
        return BookingDecision(kind, self._account(a), self._rows(a), other_rows=self._rows(b),
                               note=f"{self._note(a)} / {b['booking_date']}", decided_at=self._now())

    def _record(self, decision: BookingDecision) -> ApplyResult:
        """apply all decisions with the new one, then write state.toml - inside the caller's
        transaction: if the write fails, the database change is rolled back too. Problems of older
        decisions are reported (self.problems), they do not block this one."""
        result = DecisionApplier(self.db).apply(self.decisions.all() + [decision])
        self.problems = result.problems
        self.decisions.add(decision)
        return result

    def _booking(self, transaction_id: int):
        b = self.repo.booking_with_rank(transaction_id)
        if b is None:
            raise BookingDecisionError(f"Buchung {transaction_id} gibt es nicht")
        return b

    def _rows(self, b) -> tuple[str, ...]:
        rows = tuple(BookingDecision.row_key(r["sha256"], r["source_line"]) for r in self.repo.booking_rows(b["id"]))
        if not rows:
            raise BookingDecisionError(f"Buchung {b['id']} hat keine Dateizeile (manuell erfasst) - eine Entscheidung "
                                       "ließe sich nach einem Neuaufbau nicht wiederfinden")
        return rows

    def _account(self, b) -> str:
        return self.repo.account(b["account_id"])["storage_key"]

    @staticmethod
    def _note(b) -> str:
        return f"{b['booking_date']} {Money.format(b['amount_cents'])}"

    @staticmethod
    def _now() -> str:
        return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
