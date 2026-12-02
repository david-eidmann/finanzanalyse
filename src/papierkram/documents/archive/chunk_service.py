"""The chunk label of archived documents (sidecar keys bereich, bereich_text, bereich_offen: where the paper
lies - Gunnar separates his piles with handwritten slips 'V1 Vogler Ordner'). One way for every writer:
'papierkram dokumente bereich' and the scan stack, which completes open documents in hindsight once
their separator slip is scanned (no API call).

Every change rewrites the sidecar through DocumentStore.rewrite from the sidecar as it is on disk (a
hand edit is never lost) and indexes that document at once. The abbreviation is trimmed and stored as
written (compared case-insensitively elsewhere); the text is free text, trimmed. Setting a label ends
'offen'; marking open removes the label; an unchanged header is not rewritten."""
from __future__ import annotations

from .archive_session import ArchiveSession
from .chunk_error import ChunkError
from .stored_document import StoredDocument


class ChunkService:
    def __init__(self, session: ArchiveSession):
        self.session = session

    def set_chunk(self, doc: StoredDocument, kuerzel: str, text: str = "") -> StoredDocument:
        """label doc with kuerzel ('V1') and text ('Vogler Ordner'); ChunkError for an empty kuerzel"""
        kuerzel, text = (kuerzel or "").strip(), (text or "").strip()
        if not kuerzel:
            raise ChunkError(f"{doc.index_path}: Kürzel des Bereichs fehlt (z. B. V1)")
        if any(c in kuerzel + text for c in "\r\n"):
            raise ChunkError(f"{doc.index_path}: Bereich {kuerzel!r} - Kürzel und Text in einer Zeile")
        return self._write(doc, bereich=kuerzel, bereich_text=text, bereich_offen=False)

    def mark_open(self, doc: StoredDocument) -> StoredDocument:
        """doc's separator slip is not scanned yet: label removed, bereich_offen = true"""
        return self._write(doc, bereich="", bereich_text="", bereich_offen=True)

    def clear(self, doc: StoredDocument) -> StoredDocument:
        """no label, not open"""
        return self._write(doc, bereich="", bereich_text="", bereich_offen=False)

    def open_documents(self) -> list[StoredDocument]:
        """every archived document with bereich_offen = true (from the index the session refreshed), in
        index order (paper date, path)"""
        rows = self.session.ctx.database.query(
            "SELECT path FROM document WHERE chunk_open = 1 ORDER BY coalesce(document_date, received_on), path")
        return [self.session.store.open(r["path"]) for r in rows]

    def _write(self, doc: StoredDocument, **changes) -> StoredDocument:
        current = self.session.store.open(doc.index_path)      # the sidecar as it is now (hand edits)
        header = current.header
        if all(getattr(header, key) == value for key, value in changes.items()):
            return current
        rewritten = self.session.store.rewrite(current, header.replace(**changes))
        self.session.index_document(rewritten)
        return rewritten
