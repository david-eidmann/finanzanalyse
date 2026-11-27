"""Read-only SQLite connections to a database file (snapshots, health checks): the one place that
builds the 'file:...?mode=ro' URI. The path is percent-encoded - unquoted, a '#', '?' or '%' in a
folder name would cut the URI short and SQLite would silently open (and create) another file."""
from __future__ import annotations

import sqlite3
import urllib.parse
from pathlib import Path


class ReadOnlyDatabase:
    @staticmethod
    def uri(path: Path | str) -> str:
        posix = Path(path).resolve().as_posix()
        if posix.startswith("//"):  # UNC: an empty authority, then the path //server/share/...
            posix = "//" + posix
        return "file:" + urllib.parse.quote(posix, safe="/:") + "?mode=ro"

    @classmethod
    def connect(cls, path: Path | str) -> sqlite3.Connection:
        """raises sqlite3.OperationalError when the file does not exist (nothing is created)"""
        return sqlite3.connect(cls.uri(path), uri=True)
