"""The tables of the list 'nicht aufgenommen' (migration 0202) are not in this database yet - it was
not migrated since (a read-only connection never migrates). A reader turns SQLite's 'no such table'
into this error, so a view can say 'not available' instead of failing."""
from __future__ import annotations

import sqlite3

from ..documents_error import DocumentsError


class NotFiledTableError(DocumentsError):
    TABLES = ("document_not_filed", "document_paid_failure")

    @classmethod
    def raise_if_missing(cls, error: sqlite3.OperationalError) -> None:
        """raises this error when error is 'no such table' for one of TABLES; else returns"""
        text = str(error)
        for table in cls.TABLES:
            if f"no such table: {table}" in text:
                raise cls(f"Tabelle {table} fehlt - die Datenbank ist noch nicht auf Migration 0202 gebracht "
                          "('papierkram dokumente nicht-aufgenommen' migriert sie)") from error
