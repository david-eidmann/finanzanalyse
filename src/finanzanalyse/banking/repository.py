"""All SQL of the banking module (tables account, account_iban, import_file, bank_transaction,
transaction_source, balance_checkpoint, loan_payment). Other modules use these methods, not the
tables."""
from __future__ import annotations

import sqlite3

from ..db.database import Database
from .account_identity import AccountIdentity
from .loan_details import LoanDetails
from .parsed_balance import ParsedBalance
from .parsed_booking import ParsedBooking


class BankingRepository:
    def __init__(self, db: Database):
        self.db = db

    # --- accounts ------------------------------------------------------------------------
    def account_by_number(self, bank: str, account_number: str) -> sqlite3.Row | None:
        return self.db.query_one("SELECT * FROM account WHERE bank = ? AND account_number = ?", (bank, account_number))

    def account(self, account_id: int) -> sqlite3.Row:
        return self.db.query_one("SELECT * FROM account WHERE id = ?", (account_id,))

    def accounts(self) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM account ORDER BY bank, kind, account_number")

    def insert_account(self, identity: AccountIdentity) -> int:
        return self.db.execute(
            "INSERT INTO account (bank, account_number, kind, name, owner, storage_key) VALUES (?, ?, ?, ?, ?, ?)",
            (identity.bank, identity.account_number, identity.kind, identity.default_name, identity.owner,
             identity.storage_key)).lastrowid

    def iban_owner(self, iban: str) -> int | None:
        row = self.db.query_one("SELECT account_id FROM account_iban WHERE iban = ?", (iban,))
        return row["account_id"] if row else None

    def note_iban(self, account_id: int, iban: str, first_seen: str | None, last_seen: str | None) -> None:
        """record an IBAN of the account and widen the period in which files named it"""
        self.db.execute(
            "INSERT INTO account_iban (iban, account_id, first_seen, last_seen) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (iban) DO UPDATE SET "
            "first_seen = CASE WHEN first_seen IS NULL OR excluded.first_seen < first_seen THEN excluded.first_seen ELSE first_seen END, "
            "last_seen = CASE WHEN last_seen IS NULL OR excluded.last_seen > last_seen THEN excluded.last_seen ELSE last_seen END",
            (iban, account_id, first_seen, last_seen))
        # the current IBAN is the one the newest file names
        self.db.execute(
            "UPDATE account SET iban = (SELECT iban FROM account_iban WHERE account_id = ?1 "
            "ORDER BY last_seen IS NULL, last_seen DESC, iban LIMIT 1) WHERE id = ?1", (account_id,))

    def ibans(self, account_id: int) -> list[str]:
        return [r["iban"] for r in self.db.query("SELECT iban FROM account_iban WHERE account_id = ? "
                                                 "ORDER BY first_seen", (account_id,))]

    # --- files ---------------------------------------------------------------------------
    def import_file_by_sha(self, sha256: str) -> sqlite3.Row | None:
        return self.db.query_one("SELECT * FROM import_file WHERE sha256 = ?", (sha256,))

    def insert_import_file(self, values: dict) -> int:
        names = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        return self.db.execute(f"INSERT INTO import_file ({names}) VALUES ({marks})", tuple(values.values())).lastrowid

    def set_inserted_count(self, file_id: int, count: int) -> None:
        self.db.execute("UPDATE import_file SET inserted_count = ? WHERE id = ?", (count, file_id))

    def files(self, account_id: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM import_file WHERE account_id = ? ORDER BY period_start, id", (account_id,))

    # --- bookings ------------------------------------------------------------------------
    _GROUP_SQL = (
        "SELECT t.*, f.format AS file_format, f.period_end AS file_period_end, "
        "f.exported_at AS file_exported_at, f.sha256 AS file_sha256 "
        "FROM bank_transaction t LEFT JOIN import_file f ON f.id = t.import_file_id "
        "WHERE t.account_id = ? AND t.booking_date = ? AND t.amount_cents = ? ORDER BY t.id")

    def group(self, account_id: int, booking_date: str, amount_cents: int) -> list[sqlite3.Row]:
        """the bookings of one account, day and amount, with the rank data of their content file"""
        return self.db.query(self._GROUP_SQL, (account_id, booking_date, amount_cents))

    def insert_booking(self, account_id: int, booking: ParsedBooking, source: str, file_id: int,
                       dedup_key: str) -> int:
        content = booking.content()
        names = ["account_id", "booking_date", "amount_cents", "source", "import_file_id", "dedup_key", *content]
        values = [account_id, booking.booking_date.isoformat(), booking.amount_cents, source, file_id, dedup_key,
                  *content.values()]
        return self.db.execute(f"INSERT INTO bank_transaction ({', '.join(names)}) "
                               f"VALUES ({', '.join('?' for _ in names)})", values).lastrowid

    def update_booking(self, transaction_id: int, values: dict) -> None:
        if not values:
            return
        assignments = ", ".join(f"{name} = ?" for name in values)
        self.db.execute(f"UPDATE bank_transaction SET {assignments} WHERE id = ?", (*values.values(), transaction_id))

    def insert_source(self, file_id: int, booking: ParsedBooking, transaction_id: int, match_kind: str) -> None:
        self.db.execute("INSERT INTO transaction_source (import_file_id, source_line, source_page, transaction_id, "
                        "match_kind, raw) VALUES (?, ?, ?, ?, ?, ?)",
                        (file_id, booking.line, booking.page, transaction_id, match_kind, booking.raw))

    def insert_loan_payment(self, transaction_id: int, details: LoanDetails) -> None:
        """first text wins: a later file confirming the same installment adds nothing"""
        self.db.execute(
            "INSERT OR IGNORE INTO loan_payment (transaction_id, period_start, period_end, principal_cents, "
            "interest_cents) VALUES (?, ?, ?, ?, ?)",
            (transaction_id, details.period_start and details.period_start.isoformat(),
             details.period_end and details.period_end.isoformat(), details.principal_cents, details.interest_cents))

    # --- balances ------------------------------------------------------------------------
    def insert_balance(self, account_id: int, balance: ParsedBalance, source: str, file_id: int) -> None:
        self.db.execute("INSERT INTO balance_checkpoint (account_id, balance_date, balance_cents, source, "
                        "import_file_id, statement_ref, note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (account_id, balance.balance_date.isoformat(), balance.balance_cents, source, file_id,
                         balance.statement_ref, balance.note))

    def balances(self, account_id: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT b.*, f.original_name FROM balance_checkpoint b "
                             "LEFT JOIN import_file f ON f.id = b.import_file_id "
                             "WHERE b.account_id = ? ORDER BY b.balance_date, b.id", (account_id,))

    # --- status --------------------------------------------------------------------------
    def booking_summary(self, account_id: int) -> sqlite3.Row:
        return self.db.query_one("SELECT count(*) AS n, min(booking_date) AS first, max(booking_date) AS last, "
                                 "coalesce(sum(amount_cents), 0) AS total, count(transfer_account_id) AS transfers "
                                 "FROM bank_transaction WHERE account_id = ?",
                                 (account_id,))

    def daily_sums(self, account_id: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT booking_date, sum(amount_cents) AS total, count(*) AS n FROM bank_transaction "
                             "WHERE account_id = ? GROUP BY booking_date ORDER BY booking_date", (account_id,))

    def match_counts(self, account_id: int) -> dict[str, int]:
        rows = self.db.query("SELECT s.match_kind, count(*) AS n FROM transaction_source s "
                             "JOIN bank_transaction t ON t.id = s.transaction_id WHERE t.account_id = ? "
                             "GROUP BY s.match_kind", (account_id,))
        return {r["match_kind"]: r["n"] for r in rows}
