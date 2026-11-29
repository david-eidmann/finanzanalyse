"""Read side of the archive index: documents with their tags, Akten and references; lookup by id
prefix or file name; tag filters; full-text matches. Call ArchiveIndex.refresh() first."""
from __future__ import annotations

import datetime as dt
import re
import sqlite3
from collections import Counter
from typing import Iterable

from ...db.database import Database
from ..documents_error import DocumentsError
from .archived_document import ArchivedDocument
from .deadline_list import DeadlineList
from .folded_snippet import FoldedSnippet
from .reference import Reference
from .sidecar import Sidecar


class ArchiveRepository:
    MIN_PREFIX = 4
    HEX = re.compile(r"^[0-9a-f]+$")

    def __init__(self, db: Database):
        self.db = db

    # --- documents -----------------------------------------------------------------------------------
    def all(self) -> list[ArchivedDocument]:
        return self._load()

    def find_sha(self, sha256: str) -> ArchivedDocument | None:
        found = self._load("d.sha256 = ?", (sha256,))
        return found[0] if found else None

    def get(self, ref: str) -> ArchivedDocument:
        """ref = unique id prefix (>= 4 hex) or the stored file name (original or sidecar)"""
        ref = ref.strip()
        found = self.find(ref)
        if not found:
            hint = f" (id mit mindestens {self.MIN_PREFIX} Zeichen oder Dateiname)" if len(ref) < self.MIN_PREFIX else ""
            raise DocumentsError(f"Kein Dokument {ref!r} im Archiv{hint} - 'finanz dokumente liste' zeigt alle")
        if len(found) > 1:
            raise DocumentsError(f"{ref!r} ist mehrdeutig: " + ", ".join(f"{d.sha256[:8]} {d.file_name}" for d in found[:5]))
        return found[0]

    def find(self, ref: str) -> list[ArchivedDocument]:
        """every document ref (see get) can mean; [] when none"""
        if self.is_id_prefix(ref):
            return self._load("d.sha256 LIKE ?", (ref.strip().lower() + "%",))
        name = self.file_name(ref)
        stem = name[:-len(Sidecar.SUFFIX)] if name.lower().endswith(Sidecar.SUFFIX) else None
        if stem:
            return self._load("d.path LIKE ? ESCAPE '\\'", ("%/" + self._like(stem) + ".%",))
        return self._load("d.path LIKE ? ESCAPE '\\'", ("%/" + self._like(name),))

    @classmethod
    def is_id_prefix(cls, ref: str) -> bool:
        low = ref.strip().lower()
        return bool(cls.HEX.match(low)) and len(low) >= cls.MIN_PREFIX

    @staticmethod
    def file_name(ref: str) -> str:
        """the file name part of a ref given as a path"""
        return ref.strip().replace("\\", "/").rsplit("/", 1)[-1]

    def by_akte(self) -> dict[str, list[ArchivedDocument]]:
        result: dict[str, list[ArchivedDocument]] = {}
        for doc in self.all():
            for akte in doc.akten:
                result.setdefault(akte, []).append(doc)
        return result

    def with_akte(self, akte_key: str) -> list[ArchivedDocument]:
        return self._load("d.sha256 IN (SELECT sha256 FROM document_akte WHERE akte_key = ?)", (akte_key,))

    def with_tag(self, keys: Iterable[str]) -> list[ArchivedDocument]:
        """documents carrying at least one of these tag keys"""
        return self.with_tags([keys])

    def with_tags(self, groups: Iterable[Iterable[str]]) -> list[ArchivedDocument]:
        """documents that have, for every group, at least one of its tag keys"""
        where, params = [], []
        for group in groups:
            keys = sorted(set(group))
            where.append(f"d.sha256 IN (SELECT sha256 FROM document_tag WHERE tag_key IN ({', '.join('?' * len(keys))}))")
            params += keys
        return self._load(" AND ".join(where) or "1", params)

    def by_shas(self, shas: list[str]) -> list[ArchivedDocument]:
        """documents in the order of shas (unknown ones left out)"""
        if not shas:
            return []
        found = {d.sha256: d for d in self._load(f"d.sha256 IN ({', '.join('?' * len(shas))})", shas)}
        return [found[s] for s in shas if s in found]

    def open_deadlines(self, today: dt.date):
        """open deadline entries (see DeadlineList), sorted by date"""
        return DeadlineList.of(self.all(), today)

    # --- tags ----------------------------------------------------------------------------------------
    def tag_spellings(self) -> dict[str, Counter]:
        """tag key -> Counter of the spellings used in the sidecars (one count per document)"""
        result: dict[str, Counter] = {}
        for row in self.db.query("SELECT tag_key, tag, count(*) AS n FROM document_tag GROUP BY tag_key, tag"):
            result.setdefault(row["tag_key"], Counter())[row["tag"]] += row["n"]
        return result

    # --- full text -----------------------------------------------------------------------------------
    def fts(self, expression: str, among: set[str] | None = None) -> list[tuple[str, str]]:
        """(sha256, snippet) of the FTS matches, best first; among: restrict to these ids. The snippet
        is in the document's own spelling, also when only the folded copy matched (FoldedSnippet)."""
        s = FoldedSnippet
        try:
            rows = self.db.query(
                f"SELECT sha256, snippet(document_fts, -1, ?, ?, ?, 12) AS snip, {', '.join(s.TEXT_COLUMNS)} "
                "FROM document_fts WHERE document_fts MATCH ? ORDER BY bm25(document_fts), sha256",
                (s.OPEN, s.CLOSE, s.ELLIPSIS, expression))
        except sqlite3.OperationalError as e:
            raise DocumentsError(f"Volltextsuche fehlgeschlagen ({e}) - Suchtext prüfen") from None
        return [(r["sha256"], s.restore(r["snip"] or "", s.joined(r[c] for c in s.TEXT_COLUMNS)))
                for r in rows if among is None or r["sha256"] in among]

    # --- loading -------------------------------------------------------------------------------------
    @staticmethod
    def _like(text: str) -> str:
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def _load(self, where: str = "1", params=()) -> list[ArchivedDocument]:
        rows = self.db.query(f"SELECT d.* FROM document d WHERE {where} "
                             "ORDER BY coalesce(d.document_date, d.received_on), d.path", params)
        if not rows:
            return []
        shas = [r["sha256"] for r in rows]
        tags: dict[str, list[tuple[str, str]]] = {}
        akten: dict[str, list[str]] = {}
        refs: dict[str, list[Reference]] = {}
        for part in (shas[i:i + 500] for i in range(0, len(shas), 500)):
            marks = ", ".join("?" * len(part))
            for r in self.db.query(f"SELECT sha256, tag_key, tag FROM document_tag WHERE sha256 IN ({marks}) "
                                   "ORDER BY rowid", part):
                tags.setdefault(r["sha256"], []).append((r["tag"], r["tag_key"]))
            for r in self.db.query(f"SELECT sha256, akte_key FROM document_akte WHERE sha256 IN ({marks}) "
                                   "ORDER BY akte_key", part):
                akten.setdefault(r["sha256"], []).append(r["akte_key"])
            for r in self.db.query(f"SELECT sha256, kind, value FROM document_reference WHERE sha256 IN ({marks}) "
                                   "ORDER BY position", part):
                refs.setdefault(r["sha256"], []).append(Reference(r["kind"], r["value"]))
        return [self._document(r, tags.get(r["sha256"], []), akten.get(r["sha256"], []), refs.get(r["sha256"], []))
                for r in rows]

    @staticmethod
    def _document(r, tags, akten, refs) -> ArchivedDocument:
        day = lambda v: dt.date.fromisoformat(v) if v else None
        return ArchivedDocument(
            sha256=r["sha256"], path=r["path"], original_name=r["original_name"], received_on=day(r["received_on"]),
            document_date=day(r["document_date"]), sender=r["sender"], title=r["title"], summary=r["summary"],
            amount_cents=r["amount_cents"], due_date=day(r["due_date"]), deadline=day(r["deadline"]),
            deadline_text=r["deadline_text"], action=r["action"], pages=r["pages"], size_bytes=r["size_bytes"],
            local_only=bool(r["local_only"]), transcription_source=r["transcription_source"],
            transcription_model=r["transcription_model"], tags=tuple(t for t, _ in tags),
            tag_keys=tuple(k for _, k in tags), akten=tuple(akten), references=tuple(refs))
