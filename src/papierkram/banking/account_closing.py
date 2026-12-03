"""Records that an account was closed on a day (account.closed_on), or takes it back (docs/banking.md, "Konten").

The closing day may not lie before the account's last booking (a booking after the closing contradicts it)
nor in the future. File periods do not limit it: a statement may run past the last day of an account (a
yearly loan statement to 31.12.), and the import guard (ImportService) applies the same rule - bookings,
not periods - so closing, importing and closing again never contradict each other. Depots belong to the
depot module and are not closed here. The closing day is stored in state.toml (AccountClosings, the truth
that survives a rebuild of the database) after the database transaction, as with the booking decisions."""
from __future__ import annotations

import datetime
import sqlite3

from ..core.data_dir import DataDir
from ..db.database import Database
from .account_closings import AccountClosings
from .account_error import AccountError
from .account_lookup import AccountLookup
from .closing_change import ClosingChange
from .german_date import GermanDate
from .repository import BankingRepository


class AccountClosing:
    SKIPPED_KINDS = ("depot",)

    def __init__(self, db: Database, data_dir: DataDir, today: datetime.date | None = None):
        self.db = db
        self.repo = BankingRepository(db)
        self.closings = AccountClosings.for_data_dir(data_dir)
        self.lookup = AccountLookup(self.repo)
        self.today = today or datetime.date.today()

    def close(self, reference: str, day: datetime.date, bank: str | None = None) -> ClosingChange:
        with self.db.transaction():
            row = self._account(reference, bank)
            label = AccountLookup.label(row)
            if day > self.today:
                raise AccountError(f"{label}: Schließungstag {day:%d.%m.%Y} liegt in der Zukunft - Gunnar, "
                                   "erst eintragen, wenn das Konto geschlossen ist")
            last = self.repo.booking_summary(row["id"])["last"]
            if last is not None and last > day.isoformat():
                raise AccountError(f"{label}: Schließungstag {day:%d.%m.%Y} liegt vor der letzten Buchung am "
                                   f"{datetime.date.fromisoformat(last):%d.%m.%Y} - frühestens dieser Tag")
            self.repo.set_closed_on(row["id"], day.isoformat())
        self.closings.record(row["bank"], row["account_number"], day.isoformat())
        return ClosingChange(label, day.isoformat(), row["closed_on"])

    def reopen(self, reference: str, bank: str | None = None) -> ClosingChange:
        with self.db.transaction():
            row = self._account(reference, bank)
            self.repo.set_closed_on(row["id"], None)
        self.closings.record(row["bank"], row["account_number"], None)
        return ClosingChange(AccountLookup.label(row), None, row["closed_on"])

    @staticmethod
    def parse_day(text: str) -> datetime.date:
        """'2026-06-30' or '30.06.2026'"""
        try:
            return datetime.date.fromisoformat(text.strip())
        except ValueError:
            day, _ = GermanDate.parse_lenient(text)
            if day is None:
                raise AccountError(f"--am {text!r}: erwartet JJJJ-MM-TT oder TT.MM.JJJJ") from None
            return day

    def _account(self, reference: str, bank: str | None) -> sqlite3.Row:
        row = self.lookup.find(reference, bank)
        if row["kind"] in self.SKIPPED_KINDS:
            raise AccountError(f"{AccountLookup.label(row)} ist ein Depot - Depots gehören zum Depot-Modul "
                               "('papierkram depot status'), 'konto schliessen' gilt nur für Bankkonten")
        return row
