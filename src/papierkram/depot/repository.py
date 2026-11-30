"""Database access of the depot module: its own tables, plus insert-only/read access to the core
tables 'account' and 'import_file' through plain SQL."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

from ..db.database import Database
from .depot_errors import DepotFormatError, DepotImportError
from .depot_export import DepotExport
from .german_decimal import GermanDecimal

MICRO = Decimal(1_000_000)


class DepotRepository:
    BANK = "Consorsbank"
    ACCOUNT_NAME = "Depot"

    def __init__(self, db: Database):
        self.db = db

    # --- account / import_file ---------------------------------------------------------
    def account_for(self, export: DepotExport) -> sqlite3.Row:
        """the depot account, created on first sight (kind 'depot', bank 'Consorsbank')"""
        row = self.db.query_one("SELECT * FROM account WHERE bank = ? AND account_number = ?",
                                (self.BANK, export.depot_number))
        if row is None:
            self.db.execute(
                "INSERT INTO account (bank, kind, account_number, name, owner, storage_key) "
                "VALUES (?, 'depot', ?, ?, ?, ?)",
                (self.BANK, export.depot_number, self.ACCOUNT_NAME, export.owner,
                 f"{self.BANK.lower()}/{export.depot_number}"))
            row = self.db.query_one("SELECT * FROM account WHERE bank = ? AND account_number = ?",
                                    (self.BANK, export.depot_number))
        if row["kind"] != "depot":
            raise DepotImportError(f"Konto {export.depot_number} bei {self.BANK} ist als '{row['kind']}' "
                                   "angelegt, nicht als Depot")
        return row

    def import_file_by_sha(self, sha256: str) -> sqlite3.Row | None:
        return self.db.query_one("SELECT * FROM import_file WHERE sha256 = ?", (sha256,))

    def snapshot_at(self, account_id: int, exported_at: str) -> sqlite3.Row | None:
        return self.db.query_one("SELECT * FROM depot_snapshot WHERE account_id = ? AND exported_at = ?",
                                 (account_id, exported_at))

    def insert_import_file(self, sha256: str, account_id: int, original_name: str, stored_path: str,
                           size: int, export: DepotExport, format_id: str) -> int:
        cur = self.db.execute(
            "INSERT INTO import_file (sha256, account_id, format, original_name, stored_path, size_bytes, "
            "row_count, inserted_count, exported_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sha256, account_id, format_id, original_name, stored_path, size,
             len(export.positions), len(export.positions), export.exported_at))
        return cur.lastrowid

    # --- depot tables ------------------------------------------------------------------
    def insert_snapshot(self, account_id: int, import_file_id: int, export: DepotExport) -> int:
        cur = self.db.execute(
            "INSERT INTO depot_snapshot (account_id, import_file_id, exported_at, total_value_cents, "
            "total_gain_cents, total_today_cents) VALUES (?, ?, ?, ?, ?, ?)",
            (account_id, import_file_id, export.exported_at, export.total_value_cents,
             export.total_gain_cents, export.total_today_cents))
        snapshot_id = cur.lastrowid
        for p in export.positions:
            self.db.execute(
                "INSERT INTO depot_position (snapshot_id, security_id, quantity, cost_price_micro, "
                "cost_value_cents, price_micro, price_at, venue, value_cents, today_change_cents, gain_cents) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (snapshot_id, self._security_id(p), GermanDecimal.exact_text(p.quantity),
                 self._micro(p.cost_price, p, "Einstandskurs"), p.cost_value_cents,
                 self._micro(p.price, p, "Kurs"), p.price_at, p.venue, p.value_cents,
                 p.today_change_cents, p.gain_cents))
        return snapshot_id

    def _security_id(self, p) -> int:
        row = self.db.query_one("SELECT id, kind FROM security WHERE wkn = ?", (p.wkn,))
        if row is None:
            return self.db.execute("INSERT INTO security (wkn, name, kind) VALUES (?, ?, ?)",
                                   (p.wkn, p.name, p.kind)).lastrowid
        if row["kind"] != p.kind:
            raise DepotImportError(f"{p.name} ({p.wkn}): Gattung {p.kind!r} statt bisher {row['kind']!r}")
        return row["id"]

    @staticmethod
    def _micro(value: Decimal, p, what: str) -> int:
        scaled = value * MICRO
        if scaled != scaled.to_integral_value():
            raise DepotFormatError(f"{p.name} ({p.wkn}): {what} {value} hat mehr als 6 Nachkommastellen")
        return int(scaled)

    # --- reading -----------------------------------------------------------------------
    def depots(self, depot_number: str | None = None) -> list[sqlite3.Row]:
        sql = "SELECT DISTINCT a.* FROM account a JOIN depot_snapshot s ON s.account_id = a.id"
        params: tuple = ()
        if depot_number:
            sql += " WHERE a.account_number = ?"
            params = (depot_number,)
        return self.db.query(sql + " ORDER BY a.id", params)

    def latest_snapshots(self, account_id: int, count: int = 2) -> list[sqlite3.Row]:
        """newest first"""
        return self.db.query("SELECT * FROM depot_snapshot WHERE account_id = ? ORDER BY exported_at DESC LIMIT ?",
                             (account_id, count))

    def positions(self, snapshot_id: int) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT p.*, s.wkn, s.name, s.kind FROM depot_position p JOIN security s ON s.id = p.security_id "
            "WHERE p.snapshot_id = ? ORDER BY p.value_cents DESC, s.wkn", (snapshot_id,))
