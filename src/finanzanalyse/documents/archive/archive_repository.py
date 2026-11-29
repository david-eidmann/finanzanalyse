"""Read side of the archive index: documents with their tags, Akten and references; lookup by id
prefix or file name; tag filters; full-text matches. Call ArchiveIndex.refresh() first.

Versions (docs/archiv.md, Fassungen): every loaded document knows whether it is a valid version
(main_sha: its fassung_von names an indexed document that is itself no version) and how many valid
versions a main document has. Lookups by identity (get, find, find_sha, by_shas, all, ...) return
versions too; the lists of papers (papers, with_tags, with_akte, by_akte, open_deadlines) leave valid
versions out unless with_versions=True - the paper is shown once, through its main document. A
fassung_von that points nowhere or to another version is no valid link: that document is shown on
its own and invalid_versions() names it (a reindex problem).

A link is a pointer only (docs/archiv.md): every loaded main document carries its valid versions
(ArchivedDocument.version_files), and the paper lists filter on the whole paper - a tag or an Akte
of any of its files finds the paper (with_tags, with_akte, by_akte); with_versions=True filters
each file on its own."""
from __future__ import annotations

import dataclasses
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
from .provenance import Provenance
from .reference import Reference
from .sidecar import Sidecar


class ArchiveRepository:
    MIN_PREFIX = 4
    HEX = re.compile(r"^[0-9a-f]+$")
    # table document plus the derived version columns: the one definition of a valid link
    _VALID_MAIN = ("d.version_of <> '' AND d.version_of <> d.sha256 AND EXISTS (SELECT 1 FROM document m "
                   "WHERE m.sha256 = d.version_of AND m.version_of = '')")
    _DOCUMENTS = (f"(SELECT d.*, CASE WHEN {_VALID_MAIN} THEN d.version_of ELSE '' END AS main_sha, "
                  "CASE WHEN d.version_of = '' THEN (SELECT count(*) FROM document v WHERE v.version_of = d.sha256 "
                  "AND v.sha256 <> d.sha256) ELSE 0 END AS version_count FROM document d)")

    def __init__(self, db: Database):
        self.db = db

    # --- documents -----------------------------------------------------------------------------------
    def all(self) -> list[ArchivedDocument]:
        """every indexed document, versions included"""
        return self._load()

    def papers(self) -> list[ArchivedDocument]:
        """every paper once: main documents and documents on their own, valid versions left out"""
        return self._load(with_versions=False)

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

    def by_akte(self, with_versions: bool = False) -> dict[str, list[ArchivedDocument]]:
        """Akte -> its papers (an Akte of any file of the paper), with_versions: -> its files"""
        result: dict[str, list[ArchivedDocument]] = {}
        for doc in self._load(with_versions=with_versions):
            for akte in (doc.akten if with_versions else doc.paper_akten):
                result.setdefault(akte, []).append(doc)
        return result

    def with_akte(self, akte_key: str, with_versions: bool = False) -> list[ArchivedDocument]:
        where, params = self._of_paper("SELECT sha256 FROM document_akte WHERE akte_key = ?", (akte_key,),
                                       with_versions)
        return self._load(where, params, with_versions)

    def with_tag(self, keys: Iterable[str], with_versions: bool = False) -> list[ArchivedDocument]:
        """documents carrying at least one of these tag keys"""
        return self.with_tags([keys], with_versions)

    def with_tags(self, groups: Iterable[Iterable[str]], with_versions: bool = False) -> list[ArchivedDocument]:
        """documents (papers: any of their files) that have, for every group, at least one of its tag keys"""
        where, params = [], []
        for group in groups:
            keys = sorted(set(group))
            part, values = self._of_paper(f"SELECT sha256 FROM document_tag WHERE tag_key IN "
                                          f"({', '.join('?' * len(keys))})", keys, with_versions)
            where.append(part)
            params += values
        return self._load(" AND ".join(where) or "1", params, with_versions)

    @staticmethod
    def _of_paper(ids_query: str, params, with_versions: bool) -> tuple[str, list]:
        """the condition 'd is one of ids_query' - for a paper list: d or one of its valid versions is"""
        own = f"d.sha256 IN ({ids_query})"
        if with_versions:
            return own, list(params)
        version = (f"(d.version_of = '' AND EXISTS (SELECT 1 FROM document v WHERE v.version_of = d.sha256 "
                   f"AND v.sha256 <> d.sha256 AND v.sha256 IN ({ids_query})))")
        return f"({own} OR {version})", [*params, *params]

    def by_shas(self, shas: list[str]) -> list[ArchivedDocument]:
        """documents in the order of shas (unknown ones left out)"""
        if not shas:
            return []
        found = {d.sha256: d for d in self._load(f"d.sha256 IN ({', '.join('?' * len(shas))})", shas)}
        return [found[s] for s in shas if s in found]

    def by_text_fingerprint(self, fingerprint: str) -> list[ArchivedDocument]:
        """documents whose textabdruck is this fingerprint ([] for "")"""
        return self._load("d.text_fingerprint = ?", (fingerprint,)) if fingerprint else []

    def versions_of(self, sha256: str) -> list[ArchivedDocument]:
        """documents whose fassung_von names this id"""
        return self._load("d.version_of = ?", (sha256,)) if sha256 else []

    def mains(self) -> dict[str, str]:
        """valid version id -> its main document id"""
        return {r["sha256"]: r["main_sha"] for r in self.db.query(
            f"SELECT sha256, main_sha FROM {self._DOCUMENTS} d WHERE main_sha <> ''")}

    def invalid_versions(self) -> list[tuple[str, str, str]]:
        """(path, fassung_von, reason) of every document whose fassung_von is no valid link"""
        rows = self.db.query(
            f"SELECT d.path, d.version_of, m.sha256 AS target, m.version_of AS target_of FROM {self._DOCUMENTS} d "
            "LEFT JOIN document m ON m.sha256 = d.version_of WHERE d.version_of <> '' AND d.main_sha = '' "
            "ORDER BY d.path")
        return [(r["path"], r["version_of"], "zeigt auf kein Dokument im Archiv" if r["target"] is None
                 else f"zeigt auf eine Fassung (von {r['target_of'][:8]}…), nicht auf ein Hauptdokument")
                for r in rows]

    def open_deadlines(self, today: dt.date):
        """open deadline entries (see DeadlineList), sorted by date - each paper once"""
        return DeadlineList.of(self.papers(), today)

    def transcripts(self, shas: Iterable[str] | None = None) -> dict[str, str]:
        """id -> transcript (the sidecar text as indexed); shas None: every document"""
        if shas is None:
            return {r["sha256"]: r["body"] or "" for r in self.db.query("SELECT sha256, body FROM document_fts")}
        shas = list(shas)
        result: dict[str, str] = {}
        for part in (shas[i:i + 500] for i in range(0, len(shas), 500)):
            for r in self.db.query("SELECT sha256, body FROM document_fts WHERE sha256 IN "
                                   f"({', '.join('?' * len(part))})", part):
                result[r["sha256"]] = r["body"] or ""
        return result

    def api_tokens_by_model(self) -> list[tuple[str, int, int]]:
        """(model, input tokens, output tokens) summed over the documents transcribed by the API"""
        return [(r["model"], int(r["input"] or 0), int(r["output"] or 0)) for r in self.db.query(
            "SELECT transcription_model AS model, SUM(input_tokens) AS input, SUM(output_tokens) AS output "
            "FROM document WHERE transcription_source = 'api' GROUP BY transcription_model "
            "ORDER BY transcription_model")]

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

    def _load(self, where: str = "1", params=(), with_versions: bool = True) -> list[ArchivedDocument]:
        shown = "" if with_versions else " AND d.main_sha = ''"
        rows = self.db.query(f"SELECT d.* FROM {self._DOCUMENTS} d WHERE ({where}){shown} "
                             "ORDER BY coalesce(d.document_date, d.received_on), d.path", params)
        if not rows:
            return []
        shas = [r["sha256"] for r in rows]
        tags: dict[str, list[tuple[str, str]]] = {}
        akten: dict[str, list[str]] = {}
        refs: dict[str, list[Reference]] = {}
        origins: dict[str, list[Provenance]] = {}
        distinct: dict[str, list[str]] = {}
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
            for r in self.db.query(f"SELECT * FROM document_origin WHERE sha256 IN ({marks}) "
                                   "ORDER BY sha256, position", part):
                origins.setdefault(r["sha256"], []).append(self._origin(r))
            for r in self.db.query(f"SELECT sha256, other_sha256 FROM document_distinct WHERE sha256 IN ({marks}) "
                                   "ORDER BY rowid", part):
                distinct.setdefault(r["sha256"], []).append(r["other_sha256"])
        docs = [self._document(r, tags.get(r["sha256"], []), akten.get(r["sha256"], []), refs.get(r["sha256"], []),
                               origins.get(r["sha256"], []), distinct.get(r["sha256"], []))
                for r in rows]
        return self._with_versions(docs)

    def _with_versions(self, docs: list[ArchivedDocument]) -> list[ArchivedDocument]:
        """every main document gets its valid versions (version_files)"""
        mains = [d.sha256 for d in docs if d.version_count and not d.main_sha]
        if not mains:
            return docs
        versions: dict[str, list[ArchivedDocument]] = {}
        for part in (mains[i:i + 500] for i in range(0, len(mains), 500)):
            for v in self._load(f"d.version_of IN ({', '.join('?' * len(part))}) AND d.main_sha <> ''", part):
                versions.setdefault(v.main_sha, []).append(v)
        return [dataclasses.replace(d, version_files=tuple(versions[d.sha256])) if d.sha256 in versions else d
                for d in docs]

    @staticmethod
    def _origin(r) -> Provenance:
        return Provenance(
            r["kind"], datum=dt.date.fromisoformat(r["mail_date"]) if r["mail_date"] else None, absender=r["sender"],
            betreff=r["subject"], anhang=r["attachment"], message_id=r["message_key"], mail_id=r["mail_id"],
            pfad=r["path"], geaendert=dt.datetime.fromisoformat(r["modified_at"]) if r["modified_at"] else None)

    @staticmethod
    def _document(r, tags, akten, refs, origins, distinct) -> ArchivedDocument:
        day = lambda v: dt.date.fromisoformat(v) if v else None
        return ArchivedDocument(
            sha256=r["sha256"], path=r["path"], original_name=r["original_name"], received_on=day(r["received_on"]),
            document_date=day(r["document_date"]), sender=r["sender"], title=r["title"], summary=r["summary"],
            amount_cents=r["amount_cents"], due_date=day(r["due_date"]), deadline=day(r["deadline"]),
            deadline_text=r["deadline_text"], action=r["action"], pages=r["pages"], size_bytes=r["size_bytes"],
            local_only=bool(r["local_only"]), transcription_source=r["transcription_source"],
            transcription_model=r["transcription_model"], tags=tuple(t for t, _ in tags),
            tag_keys=tuple(k for _, k in tags), akten=tuple(akten), references=tuple(refs), origins=tuple(origins),
            text_fingerprint=r["text_fingerprint"], version_of=r["version_of"], not_version_of=tuple(distinct),
            main_sha=r["main_sha"], version_count=r["version_count"])
