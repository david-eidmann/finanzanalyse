"""A consistent copy of the live database via SQLite's backup API (safe while WAL is active),
written atomically (temp_<name>, then os.replace)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.errors import BackupError


class DatabaseSnapshot:
    @staticmethod
    def create(db_path: Path, target: Path) -> Path:
        db_path = Path(db_path)
        if not db_path.is_file():
            raise BackupError(f"Datenbank {db_path} fehlt - nichts zu sichern")
        with AtomicWriter(target).temp_file() as tmp:
            src = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
            try:
                dst = sqlite3.connect(str(tmp))
                try:
                    src.backup(dst)
                    # a standalone file: no -wal next to it in the backup folder
                    dst.execute("PRAGMA journal_mode = DELETE")
                finally:
                    dst.close()
            finally:
                src.close()
        return Path(target)
