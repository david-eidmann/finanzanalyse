"""One migration file: db/migrations/NNNN_name.sql."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import MigrationError


@dataclass(frozen=True)
class Migration:
    FILE_NAME = re.compile(r"^(?P<number>\d{4})_(?P<name>[a-z0-9_]+)\.sql$")

    number: int
    name: str
    filename: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()

    @staticmethod
    def normalise(data: bytes) -> str:
        """the SQL text that is executed and checksummed: no BOM, LF line endings - so neither a
        git autocrlf checkout (CRLF) nor an editor that adds a BOM changes the checksum of an
        applied migration (.gitattributes additionally pins *.sql to LF)"""
        return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")

    @classmethod
    def from_file(cls, path: Path) -> "Migration":
        m = cls.FILE_NAME.match(path.name)
        if not m:
            raise MigrationError(f"Migrationsdatei {path.name}: Name muss NNNN_name.sql sein "
                                 "(vier Ziffern, Kleinbuchstaben/Ziffern/_)")
        sql = cls.normalise(path.read_bytes())
        if re.search(r"^\s*(BEGIN|COMMIT|ROLLBACK)\b\s*(TRANSACTION)?\s*;", sql,
                     re.IGNORECASE | re.MULTILINE):
            raise MigrationError(f"{path.name}: keine eigenen BEGIN/COMMIT - der MigrationRunner "
                                 "führt jede Datei in einer Transaktion aus")
        return cls(int(m.group("number")), m.group("name"), path.name, sql)
