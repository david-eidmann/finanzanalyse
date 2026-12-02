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
each file on its own.

For views over thousands of documents (the local web page) nothing has to be loaded whole:
paper_ids (PaperFilter, ORDERS) gives ids only and by_shas loads one page; fts_ids ranks without
reading text and fts_snippets cuts excerpts for given ids only; dated_papers loads just the papers
DeadlineList can give entries for; the paper_* / papers_* aggregates feed ArchiveStatistics;
index_stamp tells whether the index changed."""
from __future__ import annotations

import dataclasses
import datetime as dt
import logging
import re
import sqlite3
from collections import Counter
from decimal import Decimal
from typing import Iterable

from ...db.database import Database
from ..documents_error import DocumentsError
from ..versions.sender_key import SenderKey
from .archived_document import ArchivedDocument
from .deadline_list import DeadlineList
from .folded_snippet import FoldedSnippet
from .paper_filter import PaperFilter
from .paper_traits import PaperTraits
from .provenance import Provenance
from .reference import Reference
from .search_snippet import SearchSnippet
from .snippet_budget import SnippetBudget
from .snippet_cost import SnippetCost
from .sidecar import Sidecar

log = logging.getLogger("papierkram.documents.archive.repository")


class ArchiveRepository:
    MIN_PREFIX = 4
    HEX = re.compile(r"^[0-9a-f]+$")
    # table document plus the derived version columns: the one definition of a valid link
    _VALID_MAIN = ("d.version_of <> '' AND d.version_of <> d.sha256 AND EXISTS (SELECT 1 FROM document m "
                   "WHERE m.sha256 = d.version_of AND m.version_of = '')")
    _DOCUMENTS = (f"(SELECT d.*, CASE WHEN {_VALID_MAIN} THEN d.version_of ELSE '' END AS main_sha, "
                  "CASE WHEN d.version_of = '' THEN (SELECT count(*) FROM document v WHERE v.version_of = d.sha256 "
                  "AND v.sha256 <> d.sha256) ELSE 0 END AS version_count FROM document d)")
    _DATED = "deadline IS NOT NULL OR due_date IS NOT NULL OR action <> ''"   # DeadlineList gives entries
    ORDERS = {   # paper_ids: the orders of a paper list (ties: path, the same direction)
        "date_desc": "coalesce(d.document_date, d.received_on) DESC, d.path DESC",
        "date_asc": "coalesce(d.document_date, d.received_on), d.path",
        "received_desc": "d.received_on DESC, d.path DESC",
        "importance_desc": "coalesce(d.importance, 0) DESC, coalesce(d.document_date, d.received_on) DESC, d.path DESC",
    }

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
            raise DocumentsError(f"Kein Dokument {ref!r} im Archiv{hint} - 'papierkram dokumente liste' zeigt alle")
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
        where, params = self._filter_where(PaperFilter(tag_groups=tuple(frozenset(g) for g in groups)), with_versions)
        return self._load(where, params, with_versions)

    @staticmethod
    def _of_paper(ids_query: str, params, with_versions: bool) -> tuple[str, list]:
        """the condition 'd is one of ids_query' - for a paper list: d or one of its valid versions is"""
        own = f"d.sha256 IN ({ids_query})"
        if with_versions:
            return own, list(params)
        # not correlated (SQLite computes the id list once, not once per row): the documents whose
        # fassung_von names d, are not d itself and are among the ids
        version = (f"(d.version_of = '' AND d.sha256 IN (SELECT v.version_of FROM document v WHERE "
                   f"v.version_of <> '' AND v.sha256 <> v.version_of AND v.sha256 IN ({ids_query})))")
        return f"({own} OR {version})", [*params, *params]

    def by_shas(self, shas: list[str]) -> list[ArchivedDocument]:
        """documents in the order of shas (unknown ones left out)"""
        shas = list(shas)
        found: dict[str, ArchivedDocument] = {}
        for part in (shas[i:i + 500] for i in range(0, len(shas), 500)):
            found.update((d.sha256, d) for d in self._load(f"d.sha256 IN ({', '.join('?' * len(part))})", part))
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
        return DeadlineList.of(self.dated_papers(), today)

    def dated_papers(self, paper_filter: PaperFilter | None = None) -> list[ArchivedDocument]:
        """the papers (versions left out) with a frist, faellig or handlungsbedarf on any of their files -
        the only ones DeadlineList gives entries for; paper_filter narrows further"""
        where, params = self._of_paper(f"SELECT sha256 FROM document WHERE {self._DATED}", (), False)
        if paper_filter is not None:
            more, values = self._filter_where(paper_filter, False)
            where, params = f"{where} AND {more}", [*params, *values]
        return self._load(where, params, with_versions=False)

    # --- paper lists by id (paged views) -------------------------------------------------------------
    def paper_ids(self, paper_filter: PaperFilter | None = None, order: str = "date_desc",
                  limit: int | None = None, with_versions: bool = False) -> list[str]:
        """ids of the papers (with_versions: of every file) that pass paper_filter, in order
        (ORDERS), at most limit - no document is loaded"""
        if order not in self.ORDERS:
            raise DocumentsError(f"Sortierung {order!r} unbekannt (erlaubt: {', '.join(self.ORDERS)})")
        where, params = self._filter_where(paper_filter or PaperFilter(), with_versions)
        shown = "" if with_versions else " AND d.main_sha = ''"
        tail = " LIMIT ?" if limit is not None else ""
        rows = self.db.query(f"SELECT d.sha256 FROM {self._DOCUMENTS} d WHERE ({where}){shown} "
                             f"ORDER BY {self.ORDERS[order]}{tail}", [*params, *([limit] if tail else [])])
        return [r["sha256"] for r in rows]

    def _filter_where(self, f: PaperFilter, with_versions: bool) -> tuple[str, list]:
        """the SQL condition of a PaperFilter on table alias d (see PaperFilter for the semantics)"""
        where, params = [], []

        def paper(ids_query: str, values=(), negate: bool = False) -> None:
            part, more = self._of_paper(ids_query, values, with_versions)
            where.append(f"NOT ({part})" if negate else part)
            params.extend(more)

        for group in f.tag_groups:
            keys = sorted(set(group))
            paper(f"SELECT sha256 FROM document_tag WHERE tag_key IN ({', '.join('?' * len(keys))})", keys)
        if f.akte:
            paper("SELECT sha256 FROM document_akte WHERE akte_key = ?", (f.akte,))
        if f.origin == PaperFilter.NO_ORIGIN:
            paper("SELECT sha256 FROM document_origin", negate=True)
        elif f.origin:
            paper("SELECT sha256 FROM document_origin WHERE kind = ?", (f.origin,))
        if f.has_deadline:
            paper("SELECT sha256 FROM document WHERE deadline IS NOT NULL OR due_date IS NOT NULL")
        if f.needs_action:
            paper("SELECT sha256 FROM document WHERE action <> ''")
        if f.chunk:
            chunks = self.chunks_of(f.chunk)
            paper(f"SELECT sha256 FROM document WHERE chunk IN ({', '.join('?' * len(chunks))})" if chunks
                  else "SELECT sha256 FROM document WHERE 0", chunks)
        if f.chunk_open:
            paper("SELECT sha256 FROM document WHERE chunk_open = 1")
        if f.importance_from is not None:
            paper("SELECT sha256 FROM document WHERE importance >= ?", (f.importance_from,))
        if f.category:
            main, _, sub = f.category.partition("/")
            paper("SELECT sha256 FROM document WHERE category = ?" + (" AND subcategory = ?" if sub else ""),
                  (main, sub) if sub else (main,))
        if f.trait:
            condition, values = PaperTraits().condition(f.trait)
            where.append(condition)
            params.extend(values)
        if f.sender_key:
            senders = self.senders_of_key(f.sender_key)
            where.append(f"d.sender IN ({', '.join('?' * len(senders))})" if senders else "0")
            params.extend(senders)
        if f.date_from is not None:
            where.append("coalesce(d.document_date, d.received_on) >= ?")
            params.append(f.date_from.isoformat())
        if f.date_to is not None:
            where.append("coalesce(d.document_date, d.received_on) <= ?")
            params.append(f.date_to.isoformat())
        return " AND ".join(where) or "1", params

    def senders_of_key(self, sender_key: str) -> list[str]:
        """every sender spelling in the index whose SenderKey is sender_key"""
        return [r["sender"] for r in self.db.query("SELECT DISTINCT sender FROM document ORDER BY sender")
                if SenderKey.of(r["sender"]) == sender_key]

    def chunks_of(self, chunk: str) -> list[str]:
        """every spelling of this chunk abbreviation in the index (trimmed, compared case-insensitively)"""
        key = chunk.strip().casefold()
        return [r["chunk"] for r in self.db.query("SELECT DISTINCT chunk FROM document WHERE chunk <> '' "
                                                  "ORDER BY chunk") if r["chunk"].strip().casefold() == key]

    def papers_by_chunk(self) -> list[tuple[str, str, int]]:
        """(chunk as written, its text, papers with a file of that chunk and text), most first;
        ArchiveStatistics groups the spellings"""
        return [(r["chunk"], r["chunk_text"], r["n"]) for r in self.db.query(
            "SELECT c.chunk, c.chunk_text, count(DISTINCT CASE WHEN d.main_sha <> '' THEN d.main_sha "
            f"ELSE d.sha256 END) AS n FROM document c JOIN {self._DOCUMENTS} d ON d.sha256 = c.sha256 "
            "WHERE c.chunk <> '' GROUP BY c.chunk, c.chunk_text ORDER BY n DESC, c.chunk, c.chunk_text")]

    def version_groups(self) -> list[tuple[ArchivedDocument, list[ArchivedDocument]]]:
        """(main, its valid versions) of every paper with versions, in list order - only those are loaded"""
        return [(m, list(m.version_files)) for m in self._load("d.version_count > 0", with_versions=False)
                if m.version_files]

    def index_stamp(self) -> str:
        """changes when the index changes (rows added, removed or indexed again) - cheap, opaque"""
        r = self.db.query_one("SELECT count(*) AS n, max(rowid) AS last, max(indexed_at) AS newest FROM document")
        return f"{r['n']}:{r['last'] or 0}:{r['newest'] or ''}"

    # --- aggregates per paper (ArchiveStatistics) ----------------------------------------------------
    def paper_totals(self) -> dict[str, int]:
        """papers, files, versions (valid ones), pages (of the papers' main files, unknown = 0), and per
        transcription source the files and API tokens: api_files, local_files, input_tokens, output_tokens"""
        r = self.db.query_one(
            f"SELECT count(*) AS files, coalesce(sum(d.main_sha = ''), 0) AS papers, "
            f"coalesce(sum(d.main_sha <> ''), 0) AS versions, "
            f"coalesce(sum(CASE WHEN d.main_sha = '' THEN coalesce(d.pages, 0) ELSE 0 END), 0) AS pages, "
            f"coalesce(sum(d.transcription_source = 'api'), 0) AS api_files, "
            f"coalesce(sum(d.transcription_source = 'lokal'), 0) AS local_files, "
            f"coalesce(sum(CASE WHEN d.transcription_source = 'api' THEN d.input_tokens ELSE 0 END), 0) AS input_tokens, "
            f"coalesce(sum(CASE WHEN d.transcription_source = 'api' THEN d.output_tokens ELSE 0 END), 0) AS output_tokens "
            f"FROM {self._DOCUMENTS} d")
        return {k: int(r[k]) for k in r.keys()}

    def papers_by_year(self) -> list[tuple[int, int]]:
        """(year of the paper date, papers), newest year first"""
        return [(int(r["year"]), r["n"]) for r in self.db.query(
            f"SELECT substr(coalesce(d.document_date, d.received_on), 1, 4) AS year, count(*) AS n "
            f"FROM {self._DOCUMENTS} d WHERE d.main_sha = '' GROUP BY year ORDER BY year DESC")]

    def papers_by_sender(self) -> list[tuple[str, int]]:
        """(sender spelling of the main, papers), most first"""
        return [(r["sender"], r["n"]) for r in self.db.query(
            f"SELECT d.sender, count(*) AS n FROM {self._DOCUMENTS} d WHERE d.main_sha = '' "
            "GROUP BY d.sender ORDER BY n DESC, d.sender")]

    def papers_by_value(self, values_query: str) -> list[tuple[str, int]]:
        """values_query yields (sha256, value) per file: value -> papers with a file that has it, most first"""
        return [(r["value"], r["n"]) for r in self.db.query(
            f"SELECT q.value AS value, count(DISTINCT CASE WHEN d.main_sha <> '' THEN d.main_sha ELSE d.sha256 END) "
            f"AS n FROM ({values_query}) q JOIN {self._DOCUMENTS} d ON d.sha256 = q.sha256 "
            "GROUP BY q.value ORDER BY n DESC, q.value")]

    def papers_without(self, ids_query: str) -> int:
        """papers none of whose files is among ids_query"""
        where, params = self._of_paper(ids_query, (), False)
        return self.db.query_one(f"SELECT count(*) AS n FROM {self._DOCUMENTS} d WHERE d.main_sha = '' "
                                 f"AND NOT {where}", params)["n"]

    def papers_by_category(self) -> list[tuple[str, str, int, int]]:
        """(kategorie, unterkategorie, papers, sum of their wichtigkeit) of the papers' main documents - each
        paper once ("" = none; a missing wichtigkeit counts 0), most papers first"""
        return [(r["category"], r["subcategory"], r["n"], r["weight"]) for r in self.db.query(
            "SELECT coalesce(d.category, '') AS category, coalesce(d.subcategory, '') AS subcategory, count(*) AS n, "
            f"coalesce(sum(d.importance), 0) AS weight FROM {self._DOCUMENTS} d WHERE d.main_sha = '' "
            "GROUP BY 1, 2 ORDER BY n DESC, category, subcategory")]

    def papers_with_other_category(self) -> int:
        """papers that have a valid version whose kategorie/unterkategorie differs from the main's - the category
        filter (any file of the paper) finds them under both, the counts per paper only under the main's"""
        return self.db.query_one(
            f"SELECT count(DISTINCT d.main_sha) AS n FROM {self._DOCUMENTS} d JOIN document m ON m.sha256 = d.main_sha "
            "WHERE d.main_sha <> '' AND (coalesce(d.category, '') <> coalesce(m.category, '') "
            "OR coalesce(d.subcategory, '') <> coalesce(m.subcategory, ''))")["n"]

    def papers_matching(self, conditions: list[tuple[str, list]]) -> tuple[int, list[int]]:
        """(papers, per condition the papers whose main document fulfils it) - one pass; a condition is SQL on
        alias d with its parameters (PaperTraits.condition)"""
        sums = "".join(f", coalesce(sum(CASE WHEN {sql} THEN 1 ELSE 0 END), 0) AS c{i}"
                       for i, (sql, _) in enumerate(conditions))
        params = [p for _, values in conditions for p in values]
        r = self.db.query_one(f"SELECT count(*) AS n{sums} FROM {self._DOCUMENTS} d WHERE d.main_sha = ''", params)
        return r["n"], [r[f"c{i}"] for i in range(len(conditions))]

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
        """(model, input tokens, output tokens) summed over the documents transcribed by the API whose
        sidecar holds no measured cost (transkription.kosten_usd - all sidecars written before it)"""
        return [(r["model"], int(r["input"] or 0), int(r["output"] or 0)) for r in self.db.query(
            "SELECT transcription_model AS model, SUM(input_tokens) AS input, SUM(output_tokens) AS output "
            "FROM document WHERE transcription_source = 'api' AND transcription_cost_usd IS NULL "
            "GROUP BY transcription_model ORDER BY transcription_model")]

    def api_measured_usd(self) -> Decimal:
        """the measured cost (transkription.kosten_usd) summed over the API documents that hold one -
        summed as decimals in Python, never as SQLite floats"""
        return sum((Decimal(r["cost"]) for r in self.db.query(
            "SELECT transcription_cost_usd AS cost FROM document WHERE transcription_source = 'api' "
            "AND transcription_cost_usd IS NOT NULL")), Decimal(0))

    # --- mail origins (document_origin kind mail: an attachment, or with attachment '' the mail's text) ---
    def mail_attachment_keys(self) -> frozenset[str]:
        """the message keys of the mails one of whose attachments is archived"""
        return frozenset(r["message_key"] for r in self.db.query(
            "SELECT DISTINCT message_key FROM document_origin WHERE kind = ? AND attachment <> '' "
            "AND message_key <> ''", (Provenance.MAIL,)))

    def mail_text_holders(self, message_keys: Iterable[str]) -> dict[str, frozenset[str]]:
        """the archived documents holding any of these mails as text (an origin without attachment):
        id -> the message keys of ALL its text origins"""
        keys = list(dict.fromkeys(k for k in message_keys if k))
        shas: set[str] = set()
        for part in (keys[i:i + 500] for i in range(0, len(keys), 500)):
            shas.update(r["sha256"] for r in self.db.query(
                f"SELECT DISTINCT sha256 FROM document_origin WHERE kind = ? AND attachment = '' "
                f"AND message_key IN ({', '.join('?' * len(part))})", (Provenance.MAIL, *part)))
        result: dict[str, set[str]] = {sha: set() for sha in shas}
        ordered = sorted(shas)
        for part in (ordered[i:i + 500] for i in range(0, len(ordered), 500)):
            for r in self.db.query(f"SELECT sha256, message_key FROM document_origin WHERE kind = ? AND attachment = '' "
                                   f"AND message_key <> '' AND sha256 IN ({', '.join('?' * len(part))})",
                                   (Provenance.MAIL, *part)):
                result[r["sha256"]].add(r["message_key"])
        return {sha: frozenset(found) for sha, found in result.items()}

    def related_by_mail(self, sha256: str) -> list[ArchivedDocument]:
        """the other archived documents that share a mail (message key, as attachment or as text) with
        this one - an attachment and the conversation it came with"""
        return self._load("d.sha256 <> ? AND d.sha256 IN (SELECT o.sha256 FROM document_origin o WHERE o.kind = ? "
                          "AND o.message_key <> '' AND o.message_key IN (SELECT message_key FROM document_origin "
                          "WHERE sha256 = ? AND kind = ? AND message_key <> ''))",
                          (sha256, Provenance.MAIL, sha256, Provenance.MAIL))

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
        ids = [sha for sha in self.fts_ids(expression) if among is None or sha in among]
        snippets = self.fts_snippets(expression, ids)
        return [(sha, snippets[sha].text) for sha in ids]

    def fts_ids(self, expression: str) -> list[str]:
        """ids of the FTS matches, best first (bm25, then id) - no text is read"""
        return [r["sha256"] for r in self._fts_query(
            "SELECT sha256 FROM document_fts WHERE document_fts MATCH ? ORDER BY bm25(document_fts), sha256",
            (expression,))]

    def fts_snippets(self, expression: str, shas: Iterable[str],
                     budget: SnippetBudget | None = None) -> dict[str, SearchSnippet]:
        """id -> excerpt of the match, for these ids only (the text of no other document is read); an id
        the expression does not match is left out. The excerpts are cut one by one in the order given:
        a document whose excerpt would take too long (SnippetCost) and, once a budget is spent, every
        further one gets an empty excerpt (SearchSnippet(''))."""
        s = FoldedSnippet
        shas = list(dict.fromkeys(shas))
        rows: dict[str, sqlite3.Row] = {}
        for part in (shas[i:i + 500] for i in range(0, len(shas), 500)):
            for r in self._fts_query(
                    f"SELECT rowid, sha256, {', '.join(s.TEXT_COLUMNS)}, folded FROM document_fts "
                    f"WHERE document_fts MATCH ? AND sha256 IN ({', '.join('?' * len(part))})", (expression, *part)):
                rows.setdefault(r["sha256"], r)
        cost = SnippetCost(expression)
        result: dict[str, SearchSnippet] = {}
        skipped = 0
        for sha in (sha for sha in shas if sha in rows):
            r = rows[sha]
            if (budget is not None and budget.spent()) or cost.too_high(r[c] for c in (*s.TEXT_COLUMNS, "folded")):
                result[sha] = SearchSnippet("")
                skipped += 1
                continue
            raw = self._fts_query("SELECT snippet(document_fts, -1, ?, ?, ?, 12) AS snip FROM document_fts "
                                  "WHERE document_fts MATCH ? AND rowid = ?",
                                  (s.OPEN, s.CLOSE, s.ELLIPSIS, expression, r["rowid"]))[0]["snip"] or ""
            original = s.joined(r[c] for c in s.TEXT_COLUMNS)
            result[sha] = SearchSnippet(s.restore(raw, original), s.parts(raw, original))
        if skipped:
            log.info("%d of %d excerpts left out (too many hits or time for the excerpts spent)", skipped, len(rows))
        return result

    def _fts_query(self, sql: str, params) -> list:
        try:
            return self.db.query(sql, params)
        except sqlite3.OperationalError as e:
            raise DocumentsError(f"Volltextsuche fehlgeschlagen ({e}) - Suchtext prüfen") from None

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
                origins.setdefault(r["sha256"], []).append(Provenance.of_columns(r))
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
            main_sha=r["main_sha"], version_count=r["version_count"], chunk=r["chunk"], chunk_text=r["chunk_text"],
            chunk_open=bool(r["chunk_open"]), scan_note=r["scan_note"],
            importance=r["importance"], category=r["category"], subcategory=r["subcategory"],
            classification_source=r["classification_source"],
            classification_hand=tuple(f for f in r["classification_hand"].split(",") if f))
