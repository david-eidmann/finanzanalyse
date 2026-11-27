"""DB access of the documents module: the index table document and the link table document_link
(a truth table: its rows are only re-pointed, never deleted here)."""
from __future__ import annotations

import datetime as dt

from ..db.database import Database
from .indexed_document import IndexedDocument


class DocumentRepository:
    def __init__(self, db: Database):
        self.db = db

    # --- index (inside the caller's transaction) -----------------------------------------------------
    def clear(self) -> None:
        self.db.execute("DELETE FROM document")

    def insert(self, d: IndexedDocument) -> None:
        self.db.execute(
            "INSERT INTO document (path, sha256, akte_key, document_date, kind, title, size_bytes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (d.path, d.sha256, d.akte_key, d.date.isoformat() if d.date else None, d.kind, d.title, d.size))

    def all(self) -> list[IndexedDocument]:
        rows = self.db.query("SELECT * FROM document ORDER BY akte_key, document_date, path")
        return [IndexedDocument(r["path"], r["sha256"], r["akte_key"],
                                dt.date.fromisoformat(r["document_date"]) if r["document_date"] else None,
                                r["kind"], r["title"], r["size_bytes"]) for r in rows]

    def by_akte(self) -> dict[str | None, list[IndexedDocument]]:
        result: dict[str | None, list[IndexedDocument]] = {}
        for d in self.all():
            result.setdefault(d.akte_key, []).append(d)
        return result

    def find_sha(self, sha256: str) -> list[str]:
        return [r["path"] for r in self.db.query("SELECT path FROM document WHERE sha256 = ? ORDER BY path",
                                                 (sha256,))]

    # --- links ---------------------------------------------------------------------------------------
    def reattach_links(self) -> tuple[int, list[str]]:
        """links whose document_path is gone are re-pointed to the one indexed document with the
        same SHA-256 (renamed or moved file). Returns (re-pointed, paths still unresolved)."""
        moved, unresolved = 0, []
        rows = self.db.query("SELECT l.id, l.document_path, l.document_sha256 FROM document_link l "
                             "LEFT JOIN document d ON d.path = l.document_path WHERE d.path IS NULL")
        for row in rows:
            matches = self.find_sha(row["document_sha256"])
            if len(matches) == 1:
                cur = self.db.execute("UPDATE OR IGNORE document_link SET document_path = ? WHERE id = ?",
                                      (matches[0], row["id"]))
                if cur.rowcount == 1:
                    moved += 1
                    continue
            unresolved.append(row["document_path"])
        return moved, sorted(set(unresolved))
