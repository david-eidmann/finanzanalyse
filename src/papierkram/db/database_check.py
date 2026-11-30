"""Health checks of a database file or connection (live DB, snapshots, restored files)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .read_only_database import ReadOnlyDatabase


class DatabaseCheck:
    @staticmethod
    def corruption(con: sqlite3.Connection) -> list[str]:
        """[] when PRAGMA integrity_check finds the file structurally sound"""
        return [r[0] for r in con.execute("PRAGMA integrity_check").fetchall() if r[0] != "ok"]

    @classmethod
    def connection_problems(cls, con: sqlite3.Connection) -> list[str]:
        """[] when PRAGMA integrity_check and foreign_key_check find nothing"""
        problems = cls.corruption(con)
        problems += [f"Fremdschlüssel verletzt: {r[0]} rowid {r[1]} -> {r[2]}"
                     for r in con.execute("PRAGMA foreign_key_check").fetchall()]
        return problems

    @classmethod
    def file_problems(cls, path: Path) -> list[str]:
        """checks a database file read-only (it is not modified, no WAL is created); a file
        without schema_migration is reported as not ours"""
        path = Path(path)
        if not path.is_file():
            return [f"{path} fehlt"]
        try:
            con = ReadOnlyDatabase.connect(path)
        except sqlite3.Error as e:
            return [f"{path.name}: {e}"]
        try:
            problems = cls.connection_problems(con)
            has_table = con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' "
                                    "AND name = 'schema_migration'").fetchone()
            if not has_table:
                problems.append(f"{path.name}: keine Tabelle schema_migration - keine Finanz-DB")
            elif not con.execute("SELECT count(*) FROM schema_migration").fetchone()[0]:
                problems.append(f"{path.name}: keine angewandten Migrationen")
            return problems
        except sqlite3.DatabaseError as e:
            return [f"{path.name}: {e}"]
        finally:
            con.close()
