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

    def group_sources(self, account_id: int, booking_date: str, amount_cents: int) -> dict[int, list[tuple[str, int]]]:
        """the file rows linked to the bookings of one group: transaction id -> [(file sha256, source line)]"""
        found: dict[int, list[tuple[str, int]]] = {}
        for r in self.db.query(
                "SELECT s.transaction_id, f.sha256, s.source_line FROM transaction_source s "
                "JOIN bank_transaction t ON t.id = s.transaction_id JOIN import_file f ON f.id = s.import_file_id "
                "WHERE t.account_id = ? AND t.booking_date = ? AND t.amount_cents = ?",
                (account_id, booking_date, amount_cents)):
            found.setdefault(r["transaction_id"], []).append((r["sha256"], r["source_line"]))
        return found

    def set_dedup_keys(self, keys: dict[int, str]) -> None:
        """gives bookings new keys (a group renumbered): first a temporary key each, so that
        UNIQUE (account_id, dedup_key) holds after every single statement; call inside a transaction"""
        for transaction_id in keys:
            self.db.execute("UPDATE bank_transaction SET dedup_key = ? WHERE id = ?",
                            (f"renumbering:{transaction_id}", transaction_id))
        for transaction_id, key in keys.items():
            self.db.execute("UPDATE bank_transaction SET dedup_key = ? WHERE id = ?", (key, transaction_id))

    def statement_confirmations(self, account_id: int, booking_date: str, amount_cents: int,
                                format_id: str) -> list[sqlite3.Row]:
        """which statements of a format list the bookings of a group: transaction_id,
        statement_year, statement_no (statements partition the bookings, docs/banking.md)"""
        return self.db.query(
            "SELECT DISTINCT s.transaction_id, f.statement_year, f.statement_no FROM transaction_source s "
            "JOIN bank_transaction t ON t.id = s.transaction_id JOIN import_file f ON f.id = s.import_file_id "
            "WHERE t.account_id = ? AND t.booking_date = ? AND t.amount_cents = ? AND f.format = ? "
            "AND f.statement_no IS NOT NULL", (account_id, booking_date, amount_cents, format_id))

    def unconfirmed(self, account_id: int) -> list[sqlite3.Row]:
        """bookings an export does not list although it covers their day: one row per booking and
        such file. An export (no statement) covers the days strictly inside its period - its first
        and last day may be cut - and, if filtered, only its side (debits or credits)."""
        return self.db.query(
            "SELECT t.id AS transaction_id, t.booking_date, t.amount_cents, f.id AS import_file_id, f.original_name "
            "FROM bank_transaction t JOIN import_file f ON f.account_id = t.account_id "
            "AND f.statement_no IS NULL AND f.period_start < t.booking_date AND t.booking_date < f.period_end "
            "AND (f.content_filter = 'none' OR (f.content_filter = 'debits_only' AND t.amount_cents < 0) "
            "     OR (f.content_filter = 'credits_only' AND t.amount_cents > 0)) "
            "WHERE t.account_id = ? AND NOT EXISTS (SELECT 1 FROM transaction_source s "
            "    WHERE s.transaction_id = t.id AND s.import_file_id = f.id) "
            "ORDER BY t.booking_date, t.id, f.id", (account_id,))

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

    def save_loan_payment(self, transaction_id: int, details: LoanDetails, replace: bool) -> None:
        """the figures follow the booking's content: the file whose fields the booking carries
        replaces them, any other file only adds them where there are none yet"""
        verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
        self.db.execute(
            f"{verb} INTO loan_payment (transaction_id, period_start, period_end, principal_cents, "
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
