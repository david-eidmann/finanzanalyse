"""All SQL of the banking module (tables account, account_iban, import_file, bank_transaction,
transaction_source, balance_checkpoint, loan_payment). Other modules use these methods, not the
tables."""
from __future__ import annotations

import sqlite3

from ..db.database import Database
from .account_identity import AccountIdentity
from .loan_split import LoanSplit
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

    def accounts_by_number(self, account_number: str) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM account WHERE account_number = ? ORDER BY bank, id", (account_number,))

    def set_closed_on(self, account_id: int, closed_on: str | None) -> None:
        """the day the account was closed (ISO), None: open"""
        self.db.execute("UPDATE account SET closed_on = ? WHERE id = ?", (closed_on, account_id))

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

    def iban_first_seen(self, iban: str) -> str | None:
        """the earliest booking date of the files naming this IBAN (ISO), None when unknown or not recorded"""
        row = self.db.query_one("SELECT first_seen FROM account_iban WHERE iban = ?", (iban,))
        return row["first_seen"] if row else None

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
    _RANKED_SQL = (
        "SELECT t.*, f.format AS file_format, f.period_end AS file_period_end, "
        "f.exported_at AS file_exported_at, f.sha256 AS file_sha256, f.original_name AS file_name "
        "FROM bank_transaction t LEFT JOIN import_file f ON f.id = t.import_file_id ")

    def group(self, account_id: int, booking_date: str, amount_cents: int) -> list[sqlite3.Row]:
        """the bookings of one account, day and amount, with the rank data of their content file"""
        return self.db.query(self._RANKED_SQL + "WHERE t.account_id = ? AND t.booking_date = ? "
                             "AND t.amount_cents = ? ORDER BY t.id", (account_id, booking_date, amount_cents))

    def booking_with_rank(self, transaction_id: int) -> sqlite3.Row | None:
        return self.db.query_one(self._RANKED_SQL + "WHERE t.id = ?", (transaction_id,))

    def booking_rows(self, transaction_id: int) -> list[sqlite3.Row]:
        """the file rows of a booking: sha256, original_name, format, period, source_line, page, match_kind, raw"""
        return self.db.query(
            "SELECT f.id AS import_file_id, f.sha256, f.original_name, f.format, f.period_start, f.period_end, "
            "s.source_line, s.source_page, s.match_kind, s.raw FROM transaction_source s "
            "JOIN import_file f ON f.id = s.import_file_id WHERE s.transaction_id = ? "
            "ORDER BY f.period_start, f.id, s.source_line", (transaction_id,))

    def bookings_of_rows(self, rows: list[tuple[str, int]]) -> set[int]:
        """the bookings that the given file rows ((sha256, line)) belong to"""
        found = set()
        for sha256, line in rows:
            r = self.db.query_one("SELECT s.transaction_id FROM transaction_source s JOIN import_file f "
                                  "ON f.id = s.import_file_id WHERE f.sha256 = ? AND s.source_line = ?", (sha256, line))
            if r is not None:
                found.add(r["transaction_id"])
        return found

    def booking_references(self) -> list[tuple[str, str]]:
        """every (table, column) with a foreign key to bank_transaction, from the live schema"""
        found = []
        for t in self.db.query("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
            for fk in self.db.query(f'PRAGMA foreign_key_list("{t["name"]}")'):
                if fk["table"] == "bank_transaction":
                    found.append((t["name"], fk["from"]))
        return found

    def merge_candidates(self, transaction_id: int, max_days: int) -> list[sqlite3.Row]:
        """bookings of the same account and amount within max_days that no file lists together with
        the given one and that Gunnar did not mark as distinct from it"""
        return self.db.query(
            self._RANKED_SQL + "JOIN bank_transaction x ON x.id = ?1 "
            "WHERE t.account_id = x.account_id AND t.amount_cents = x.amount_cents AND t.id <> x.id "
            "AND abs(julianday(t.booking_date) - julianday(x.booking_date)) <= ?2 "
            "AND NOT EXISTS (SELECT 1 FROM transaction_source a JOIN transaction_source b "
            "    ON a.import_file_id = b.import_file_id WHERE a.transaction_id = t.id AND b.transaction_id = x.id) "
            "AND NOT EXISTS (SELECT 1 FROM booking_acknowledgement k WHERE k.kind = 'distinct' "
            "    AND k.transaction_id = min(t.id, x.id) AND k.other_transaction_id = max(t.id, x.id)) "
            "ORDER BY abs(julianday(t.booking_date) - julianday(x.booking_date)), t.id", (transaction_id, max_days))

    def undecided_pairs(self) -> list[sqlite3.Row]:
        """two bookings of one account, day and amount that no file lists together (their count rests on
        the rule 'statements add up', not on one file showing both), unless marked distinct"""
        return self.db.query(
            "SELECT a.id AS first, b.id AS second FROM bank_transaction a JOIN bank_transaction b "
            "ON b.account_id = a.account_id AND b.booking_date = a.booking_date AND b.amount_cents = a.amount_cents "
            "AND b.id > a.id WHERE NOT EXISTS (SELECT 1 FROM transaction_source x JOIN transaction_source y "
            "    ON x.import_file_id = y.import_file_id WHERE x.transaction_id = a.id AND y.transaction_id = b.id) "
            "AND NOT EXISTS (SELECT 1 FROM booking_acknowledgement k WHERE k.kind = 'distinct' "
            "    AND k.transaction_id = a.id AND k.other_transaction_id = b.id) ORDER BY a.booking_date, a.id")

    def import_file_ids(self, sha256s: list[str]) -> dict[str, int]:
        return {sha: r["id"] for sha in sha256s
                if (r := self.db.query_one("SELECT id FROM import_file WHERE sha256 = ?", (sha,))) is not None}

    def replace_acknowledgements(self, rows: list[tuple[str, int, int | None, int | None]]) -> None:
        """the applied form of the decisions 'real' and 'distinct' as a whole: (kind, transaction_id,
        other_transaction_id, import_file_id); call inside a transaction"""
        self.db.execute("DELETE FROM booking_acknowledgement")
        for row in sorted(set(rows), key=lambda r: (r[0], r[1], r[2] or 0, r[3] or 0)):
            self.db.execute("INSERT INTO booking_acknowledgement (kind, transaction_id, other_transaction_id, "
                            "import_file_id) VALUES (?, ?, ?, ?)", row)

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
            "AND NOT EXISTS (SELECT 1 FROM booking_acknowledgement k WHERE k.kind = 'real' "
            "    AND k.transaction_id = t.id AND k.import_file_id = f.id) "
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

    def account_bookings(self, account_id: int) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM bank_transaction WHERE account_id = ? ORDER BY booking_date, id",
                             (account_id,))

    def replace_loan_payments(self, account_id: int, splits: list[LoanSplit]) -> None:
        """loan_payment of one account is derived as a whole (LoanPaymentDeriver); call inside a transaction"""
        self.db.execute("DELETE FROM loan_payment WHERE transaction_id IN "
                        "(SELECT id FROM bank_transaction WHERE account_id = ?)", (account_id,))
        for s in splits:
            self.db.execute(
                "INSERT INTO loan_payment (transaction_id, period_start, period_end, principal_cents, interest_cents, "
                "principal_source, interest_source, interest_transaction_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (s.transaction_id, s.period_start, s.period_end, s.principal_cents, s.interest_cents,
                 s.principal_source, s.interest_source, s.interest_transaction_id))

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
