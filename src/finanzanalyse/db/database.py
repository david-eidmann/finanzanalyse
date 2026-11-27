"""SQLite access: one connection in autocommit mode (isolation_level=None), so transactions are
always explicit via transaction(). Foreign keys on, WAL, rows as sqlite3.Row. synchronous is FULL:
a commit is on disk before a command goes on to move raw files or to report success (in WAL
mode NORMAL may lose the last commits on a power failure; the write volume here is tiny)."""
from __future__ import annotations

import contextlib
import itertools
import sqlite3
from pathlib import Path
from typing import Iterator, Sequence

from .database_check import DatabaseCheck


class Database:
    BUSY_TIMEOUT_MS = 5000
    _savepoints = itertools.count(1)

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(f"PRAGMA busy_timeout = {self.BUSY_TIMEOUT_MS}")
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA journal_mode = WAL")
        self.connection.execute("PRAGMA synchronous = FULL")

    # --- statements --------------------------------------------------------------------
    def execute(self, sql: str, params: Sequence | dict = ()) -> sqlite3.Cursor:
        return self.connection.execute(sql, params)

    def executemany(self, sql: str, rows) -> sqlite3.Cursor:
        return self.connection.executemany(sql, rows)

    def query(self, sql: str, params: Sequence | dict = ()) -> list[sqlite3.Row]:
        return self.connection.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence | dict = ()) -> sqlite3.Row | None:
        return self.connection.execute(sql, params).fetchone()

    @contextlib.contextmanager
    def transaction(self) -> Iterator["Database"]:
        """BEGIN IMMEDIATE ... COMMIT, ROLLBACK on an exception; nested calls use savepoints"""
        con = self.connection
        if con.in_transaction:
            name = f"sp_{next(self._savepoints)}"
            con.execute(f"SAVEPOINT {name}")
            try:
                yield self
            except BaseException:
                if con.in_transaction:  # SQLite may have rolled back everything already
                    con.execute(f"ROLLBACK TO {name}")
                    con.execute(f"RELEASE {name}")
                raise
            con.execute(f"RELEASE {name}")
            return
        con.execute("BEGIN IMMEDIATE")
        try:
            yield self
            con.execute("COMMIT")
        except BaseException:
            # also after a failed COMMIT: never leave a transaction open, the next transaction()
            # would nest into it as a savepoint and its work would never be committed. SQLite
            # has already rolled back after some errors (disk full), hence the check.
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise

    # --- checks ------------------------------------------------------------------------
    def table_names(self) -> set[str]:
        rows = self.query("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
        return {r["name"] for r in rows}

    def integrity_problems(self) -> list[str]:
        """[] when PRAGMA integrity_check and foreign_key_check find nothing"""
        return DatabaseCheck.connection_problems(self.connection)

    def checkpoint(self) -> None:
        """fold the WAL into the main file and truncate it (before the file is replaced)"""
        self.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # --- lifecycle ---------------------------------------------------------------------
    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
