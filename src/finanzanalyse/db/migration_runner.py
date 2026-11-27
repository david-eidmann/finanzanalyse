"""Applies the numbered SQL files of db/migrations/ that the database has not seen yet.

Parallel modules add files in reserved number ranges (0001-0099 foundation, 0100 banking,
0200 documents, 0300 analysis, 0400 contracts, 0500 depot, 0600 mail, 0700 automation), so a
file can arrive with a number lower than one already applied: the runner applies every file not recorded in schema_migration, in number
order, and does not insist on a gap-free sequence. Inconsistencies raise MigrationError:
two files with the same number, an applied file that changed (checksum) or disappeared.

Before anything is applied to a database that already has migrations, before_apply is called
(the application passes a backup snapshot there)."""
from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Callable

from ..core.errors import MigrationError
from .database import Database
from .migration import Migration

log = logging.getLogger("finanzanalyse.db.migrations")

DEFAULT_DIR = Path(__file__).resolve().parent / "migrations"

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migration (
    filename   TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL,
    checksum   TEXT NOT NULL
)"""


class MigrationRunner:
    def __init__(self, database: Database, directory: Path = DEFAULT_DIR,
                 before_apply: Callable[[list[Migration]], None] | None = None):
        self.db = database
        self.directory = Path(directory)
        self.before_apply = before_apply

    def available(self) -> list[Migration]:
        if not self.directory.is_dir():
            raise MigrationError(f"Migrationsordner {self.directory} fehlt")
        migrations = [Migration.from_file(p) for p in sorted(self.directory.glob("*.sql"))]
        by_number: dict[int, Migration] = {}
        for m in migrations:
            other = by_number.setdefault(m.number, m)
            if other is not m:
                raise MigrationError(f"Zwei Migrationen mit Nummer {m.number:04d}: "
                                     f"{other.filename} und {m.filename}")
        return sorted(migrations, key=lambda m: m.number)

    def applied(self) -> dict[str, str]:
        """filename -> checksum of everything recorded in schema_migration"""
        self.db.execute(CREATE_TABLE)
        return {r["filename"]: r["checksum"]
                for r in self.db.query("SELECT filename, checksum FROM schema_migration")}

    def pending(self) -> list[Migration]:
        available = self.available()
        applied = self.applied()
        known = {m.filename: m for m in available}
        for filename, checksum in applied.items():
            if filename not in known:
                raise MigrationError(f"Migration {filename} ist in der DB eingetragen, die Datei "
                                     "fehlt aber - ist der Code älter als die Datenbank?")
            if known[filename].checksum != checksum:
                raise MigrationError(f"Migration {filename} wurde nach dem Anwenden geändert - "
                                     "angewandte Migrationen nie ändern, sondern eine neue anlegen")
        return [m for m in available if m.filename not in applied]

    def migrate(self) -> list[Migration]:
        """apply all pending migrations; returns them"""
        had_any = bool(self.applied())
        pending = self.pending()
        if not pending:
            return []
        if had_any and self.before_apply is not None:
            self.before_apply(pending)
        newest = max((int(f[:4]) for f in self.applied()), default=0)
        for m in pending:
            if m.number < newest:
                log.info("migration %s is older than the newest applied one (%04d), applying it "
                         "out of order", m.filename, newest)
            self._apply(m)
        return pending

    def _apply(self, m: Migration) -> None:
        con = self.db.connection
        log.info("applying migration %s", m.filename)
        con.execute("PRAGMA foreign_keys = OFF")  # allows table rebuilds; checked before COMMIT
        try:
            con.executescript("BEGIN IMMEDIATE;\n" + m.sql + "\n;")
            bad = con.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise MigrationError(f"{m.filename}: verletzt Fremdschlüssel in {bad[0][0]} "
                                     f"({len(bad)} Zeile(n))")
            con.execute("INSERT INTO schema_migration (filename, applied_at, checksum) VALUES (?, ?, ?)",
                        (m.filename, datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         m.checksum))
            con.execute("COMMIT")
        except Exception as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            if isinstance(e, MigrationError):
                raise
            raise MigrationError(f"Migration {m.filename} fehlgeschlagen: {e}") from e
        finally:
            con.execute("PRAGMA foreign_keys = ON")
