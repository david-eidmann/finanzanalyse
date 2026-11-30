"""DB access of the documents module for the link table document_link (a truth table: its rows are
only re-pointed, and deleted only with their document when Gunnar removes it - drop_links).

The table document is the index of the archive daten/dokumente/ (written only by
archive.ArchiveIndex, read by archive.ArchiveRepository); a link names an archived original by its
index path and its SHA-256."""
from __future__ import annotations

import logging

from ..db.database import Database

log = logging.getLogger("finanzanalyse.documents.repository")


class DocumentRepository:
    def __init__(self, db: Database):
        self.db = db

    def find_sha(self, sha256: str) -> list[str]:
        return [r["path"] for r in self.db.query("SELECT path FROM document WHERE sha256 = ? ORDER BY path",
                                                 (sha256,))]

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
        if moved or unresolved:
            log.info("document links: %d re-pointed, %d unresolved", moved, len(set(unresolved)))
        return moved, sorted(set(unresolved))

    def links_of(self, sha256: str) -> list[dict]:
        """the booking links of one document (by its content hash)"""
        rows = self.db.query("SELECT document_path, transaction_id, linked_by, rejected, note FROM document_link "
                             "WHERE document_sha256 = ? ORDER BY id", (sha256,))
        return [dict(r) for r in rows]

    def drop_links(self, sha256: str) -> int:
        """the booking links of a document Gunnar removed from the archive ('dokumente entfernen --ja';
        they are kept in its removal record first) - the only place links are deleted"""
        return self.db.execute("DELETE FROM document_link WHERE document_sha256 = ?", (sha256,)).rowcount
