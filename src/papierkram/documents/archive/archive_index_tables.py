"""Write side of the archive index (document, document_tag, document_akte, document_reference,
document_origin, document_distinct, document_fts): one stored document in, rows out. Runs inside the
caller's transaction."""
from __future__ import annotations

from ...core.text_folding import TextFolding
from ...db.database import Database
from .classification_info import ClassificationInfo
from .folded_snippet import FoldedSnippet
from .provenance import Provenance
from .stored_document import StoredDocument
from .tag_key import TagKey


class ArchiveIndexTables:
    TABLES = ("document_tag", "document_akte", "document_reference", "document_origin", "document_distinct",
              "document")

    def __init__(self, db: Database):
        self.db = db

    def clear(self) -> None:
        self.db.execute("DELETE FROM document_fts")
        for table in self.TABLES:
            self.db.execute(f"DELETE FROM {table}")

    def delete(self, sha256: str) -> None:
        self.db.execute("DELETE FROM document_fts WHERE sha256 = ?", (sha256,))
        self.db.execute("DELETE FROM document WHERE sha256 = ?", (sha256,))   # cascades

    def delete_at(self, path: str) -> None:
        """the row indexed under this path, if any"""
        row = self.db.query_one("SELECT sha256 FROM document WHERE path = ?", (path,))
        if row is not None:
            self.delete(row["sha256"])

    def known(self) -> dict[str, tuple[str, str, str, int]]:
        """sidecar-independent identity of every indexed row: path -> (sha256, path, sidecar_sha256, size)"""
        return {r["path"]: (r["sha256"], r["path"], r["sidecar_sha256"], r["size_bytes"])
                for r in self.db.query("SELECT sha256, path, sidecar_sha256, size_bytes FROM document")}

    def insert(self, doc: StoredDocument, size_bytes: int) -> None:
        h = doc.header
        t = h.transkription
        iso = lambda d: d.isoformat() if d else None
        self.db.execute(
            "INSERT INTO document (sha256, path, sidecar_sha256, original_name, received_on, document_date, "
            "sender, title, summary, amount_cents, due_date, deadline, deadline_text, action, pages, "
            "size_bytes, local_only, transcription_source, transcription_model, prompt_version, "
            "transcribed_on, input_tokens, output_tokens, text_fingerprint, version_of, transcription_cost_usd, "
            "chunk, chunk_text, chunk_open, scan_note, importance, category, subcategory, classification_source, "
            "classification_hand) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?, ?, ?)",
            (h.id, doc.index_path, doc.sidecar_sha256, h.original, iso(h.eingang), iso(h.datum), h.absender,
             h.titel, h.zusammenfassung, h.betrag_cent, iso(h.faellig), iso(h.frist), h.frist_text,
             h.handlungsbedarf, h.seiten, size_bytes, int(h.nur_lokal), t.quelle, t.modell, t.prompt_version,
             iso(t.datum), t.input_tokens, t.output_tokens, h.textabdruck, h.fassung_von,
             str(t.kosten_usd) if t.kosten_usd is not None else None, h.bereich, h.bereich_text,
             int(h.bereich_offen), h.scan_hinweis, h.wichtigkeit, h.kategorie, h.unterkategorie,
             h.einstufung.quelle if h.einstufung is not None else "",
             ",".join(f for f in ClassificationInfo.FIELDS if f in h.classification_by_hand())))
        keys = {}
        for tag in h.tags:
            keys.setdefault(TagKey.of(tag), tag)          # the first spelling of a key wins
        self.db.executemany("INSERT INTO document_tag (sha256, tag_key, tag) VALUES (?, ?, ?)",
                            [(h.id, k, tag) for k, tag in keys.items()])
        self.db.executemany("INSERT INTO document_akte (sha256, akte_key) VALUES (?, ?)",
                            [(h.id, k) for k in dict.fromkeys(h.akten)])
        self.db.executemany("INSERT INTO document_reference (sha256, position, kind, value) VALUES (?, ?, ?, ?)",
                            [(h.id, i, r.art, r.wert) for i, r in enumerate(h.referenzen, 1)])
        self.db.executemany(
            f"INSERT INTO document_origin (sha256, position, {', '.join(Provenance.COLUMNS)}) "
            f"VALUES (?, ?, {', '.join('?' for _ in Provenance.COLUMNS)})",
            [(h.id, i, *p.columns()) for i, p in enumerate(h.herkunft, 1)])
        self.db.executemany("INSERT INTO document_distinct (sha256, other_sha256) VALUES (?, ?)",
                            [(h.id, other) for other in h.nicht_fassung_von])
        columns = (h.titel, h.absender, h.zusammenfassung,
                   " ".join(dict.fromkeys([*h.tags, *keys])),   # spelling and key: 'Gärtnerei gaertnerei'
                   " ".join(f"{r.art} {r.wert}" for r in h.referenzen), doc.text)
        joined = FoldedSnippet.joined(columns)
        folded = TextFolding.fold(joined)
        self.db.execute(
            "INSERT INTO document_fts (sha256, title, sender, summary, tags, refs, body, folded) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (h.id, *columns, folded if folded != joined else ""))
