"""A consistent copy of the live database via SQLite's backup API (safe while WAL is active, a
WAL left behind by a crashed process is included), written atomically (temp_<name>, then
os.replace). The copy is checked with PRAGMA integrity_check before it replaces an older file of
the same name: a damaged database never overwrites a good backup, and the rotation that follows
a snapshot never runs for it."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.errors import BackupError
from ..db.database_check import DatabaseCheck
from ..db.read_only_database import ReadOnlyDatabase


class DatabaseSnapshot:
    @staticmethod
    def create(db_path: Path, target: Path) -> Path:
        db_path, target = Path(db_path), Path(target)
        if not db_path.is_file():
            raise BackupError(f"Datenbank {db_path} fehlt - nichts zu sichern")
        try:
            with AtomicWriter(target).temp_file() as tmp:
                src = ReadOnlyDatabase.connect(db_path)
                try:
                    dst = sqlite3.connect(str(tmp))
                    try:
                        src.backup(dst)
                        # a standalone file: no -wal next to it in the backup folder
                        dst.execute("PRAGMA journal_mode = DELETE")
                        damage = DatabaseCheck.corruption(dst)
                    finally:
                        dst.close()
                finally:
                    src.close()
                if damage:
                    raise BackupError(f"Datenbank {db_path} ist beschädigt ({damage[0]}) - "
                                      f"{target.name} nicht geschrieben")
        except sqlite3.DatabaseError as e:
            raise BackupError(f"Datenbank {db_path} lässt sich nicht lesen ({e}) - "
                              f"{target.name} nicht geschrieben") from e
        return target
