"""A read-only SQLite connection (ReadOnlyDatabase: mode=ro, plus query_only) with the reading part of the
Database interface (query, query_one, rows as sqlite3.Row) - what the documents read classes
(ArchiveRepository, ...) need. There is no execute and no transaction: nothing can be written through it.
Open per request and close before the answer is sent (ArchiveReader); a WAL reader never blocks the writer
of a 'papierkram' run in another shell.

interrupt_when(check): check is asked every PROGRESS_STEPS steps of SQLite's virtual machine (its progress
handler); once it answers True the running statement stops with sqlite3.OperationalError ('interrupted',
sqlite_errorcode SQLITE_INTERRUPT). SQLite asks only between two steps: one long call inside a step (FTS5's
snippet() on a crafted text) is not cut - SnippetCost keeps those short."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Callable, Sequence

from ..db.read_only_database import ReadOnlyDatabase


class ReadOnlyConnection:
    BUSY_TIMEOUT_MS = 2000
    PROGRESS_STEPS = 1000       # a few microseconds of SQLite work between two questions: cheap and prompt

    def __init__(self, path: Path):
        self.path = Path(path)
        self.connection = ReadOnlyDatabase.connect(self.path)
        try:
            self.connection.row_factory = sqlite3.Row
            self.connection.execute(f"PRAGMA busy_timeout = {self.BUSY_TIMEOUT_MS}")
            self.connection.execute("PRAGMA query_only = ON")
        except BaseException:
            self.connection.close()
            raise

    def interrupt_when(self, check: Callable[[], bool]) -> None:
        """stop any statement of this connection once check() answers True (see above)"""
        self.connection.set_progress_handler(lambda: 1 if check() else 0, self.PROGRESS_STEPS)

    @staticmethod
    def was_interrupted(error: BaseException | None) -> bool:
        """error or one of the errors it was raised from is SQLite's 'interrupted' (also when a read class
        wrapped it into its own error)"""
        for _ in range(10):
            if error is None:
                return False
            if isinstance(error, sqlite3.OperationalError) and \
                    getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
                return True
            error = error.__cause__ or error.__context__
        return False

    def query(self, sql: str, params: Sequence | dict = ()) -> list[sqlite3.Row]:
        return self.connection.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence | dict = ()) -> sqlite3.Row | None:
        return self.connection.execute(sql, params).fetchone()

    def close(self) -> None:
        self.connection.close()
