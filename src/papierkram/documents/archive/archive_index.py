"""The archive index in the DB, built from the sidecars (design section 4). Three operations, all
giving the same tables:

- rebuild(): clear the index tables and read every sidecar ('papierkram dokumente reindex');
- refresh(): hash every sidecar, re-read only new or changed ones, drop rows whose sidecar is gone
  (called at the start of every reading command, so hand edits are picked up);
- index_document(): put one document the store has just written into the index (after an intake
  or a sidecar rewrite), without walking the archive.

Each document is inserted under its own savepoint: a value the index cannot hold is an
ArchiveProblem ('index') of that one file, never a crash of the command. rebuild and refresh re-point
document_link rows whose path is gone (via the sha256) and report what is out of order; the run
continues. rebuild(check_originals=True) also re-hashes every original against its id
('reindex --pruefen'). refresh names every file of the archive that drops out of the index
(ArchiveProblem.HIDING_KINDS: unreadable sidecar, 'index', id or name wrong, duplicate id, original or
sidecar missing) with file and reason - on stderr when the caller prints machine-readable output."""
from __future__ import annotations

import logging
import sqlite3

from ...contracts.repository import ContractRepository
from ...core.file_hash import FileHash
from ..repository import DocumentRepository
from .archive_index_tables import ArchiveIndexTables
from .archive_repository import ArchiveRepository
from .archive_problem import ArchiveProblem
from .document_store import DocumentStore
from .index_report import IndexReport
from .store_slot import StoreSlot
from .stored_document import StoredDocument

log = logging.getLogger("papierkram.documents.archive.index")


class ArchiveIndex:
    def __init__(self, ctx):
        self.ctx = ctx
        self.store = DocumentStore(ctx.data_dir)

    def rebuild(self, check_originals: bool = False) -> IndexReport:
        db = self.ctx.database
        tables = ArchiveIndexTables(db)
        listing = self.store.listing()
        report = IndexReport(problems=list(listing.problems))
        report.problems += [ArchiveProblem("zwischendatei", self.store.index_path(p), "nie fertig geschrieben")
                            for p in listing.temp_files]
        with db.transaction():
            before = set(tables.known())
            tables.clear()
            indexed = set()
            for item in self.store.walk():
                if not item.ok:
                    report.problems.append(item.problem)
                    continue
                if not self._insert(tables, item.document, item.slot.size_bytes, report):
                    continue
                indexed.add(item.slot.index_path)
                if check_originals and FileHash.sha256(item.slot.original_path) != item.sha256:
                    report.problems.append(ArchiveProblem("inhalt", item.slot.index_path,
                                                          f"Hash weicht von id {item.sha256[:8]}… ab"))
            report.read = len(indexed)
            report.removed = len(before - indexed)
            self._finish(report)
        log.info("dokumente reindex: %s", report.summary())
        return report

    def refresh(self, quiet: bool = False, announce: bool = True) -> IndexReport:
        """quiet: machine-readable output follows - documents that drop out are named on stderr,
        nothing else is said. Otherwise they are named and one line counts the other problems
        ('papierkram dokumente reindex' shows them in full). announce=False: say nothing (a refresh
        right after a write of the same command)."""
        db = self.ctx.database
        tables = ArchiveIndexTables(db)
        known = tables.known()

        def unchanged(slot: StoreSlot) -> str | None:
            row = known.get(slot.index_path)
            if row and row[2] == slot.sidecar_sha256 and row[3] == slot.size_bytes:
                return row[0]
            return None

        report = IndexReport(problems=list(self.store.listing().problems))
        with db.transaction():
            items = list(self.store.walk(unchanged))
            keep = {i.slot.index_path for i in items if i.ok and i.document is None}
            for path, row in known.items():
                if path not in keep:
                    tables.delete(row[0])
            indexed = set(keep)
            for item in items:
                if not item.ok:
                    report.problems.append(item.problem)
                elif item.document is not None and self._insert(tables, item.document, item.slot.size_bytes, report):
                    indexed.add(item.slot.index_path)
                    report.read += 1
            report.removed = len(set(known) - indexed)
            self._finish(report)
        if report.read or report.removed:
            log.info("dokumente refresh: %s", report.summary())
        if announce:
            self.announce(report, quiet)
        return report

    def announce(self, report: IndexReport, quiet: bool) -> None:
        out = self.ctx.output
        say = out.alert if quiet else out.warn
        hidden = [p for p in report.problems if p.hides_document]
        for p in hidden:
            say(f"{p.path} fehlt in Liste, Suche und Fristen - {ArchiveProblem.KIND_LABELS[p.kind]}: {p.text}")
        others = len(report.problems) - len(hidden)
        if others and not quiet:
            out.warn(f"{others} weitere(s) Problem(e) im Dokumentenarchiv - 'papierkram dokumente reindex' zeigt sie.")

    def index_document(self, doc: StoredDocument) -> IndexReport:
        """doc was just written by the store (add or rewrite): replace its rows, nothing else is
        read. A value the index cannot hold is a problem in the report, as in refresh."""
        db = self.ctx.database
        tables = ArchiveIndexTables(db)
        slot = self.store.stored(doc)
        report = IndexReport()
        with db.transaction():
            tables.delete_at(slot.index_path)
            tables.delete(doc.sha256)
            if self._insert(tables, doc, slot.size_bytes, report):
                report.read = 1
            report.links_reattached, _ = DocumentRepository(db).reattach_links()
            report.documents = self._count()
        return report

    def _insert(self, tables: ArchiveIndexTables, doc: StoredDocument, size_bytes: int, report: IndexReport) -> bool:
        """one document under its own savepoint; False (and a problem) when the index refuses it"""
        try:
            with self.ctx.database.transaction():
                tables.insert(doc, size_bytes)
        except (sqlite3.Error, OverflowError) as e:
            log.warning("index refused %s: %s", doc.index_path, e)
            report.problems.append(ArchiveProblem("index", doc.index_path,
                                                  f"{doc.sidecar_path.name}: {type(e).__name__}: {e}"))
            return False
        return True

    def _finish(self, report: IndexReport) -> None:
        """links, Akten references and the count - the same for rebuild and refresh"""
        db = self.ctx.database
        report.links_reattached, unresolved = DocumentRepository(db).reattach_links()
        report.problems += [ArchiveProblem("verknuepfung", p, "Dokument einer Buchungs-Verknüpfung fehlt "
                                           "(weder Pfad noch Inhalt im Archiv)") for p in unresolved]
        akten = set(ContractRepository(db).keys())
        for row in db.query("SELECT d.path, a.akte_key FROM document_akte a JOIN document d USING (sha256) "
                            "ORDER BY d.path, a.akte_key"):
            if row["akte_key"] not in akten:
                report.problems.append(ArchiveProblem("akte", row["path"], f"Akte {row['akte_key']} unbekannt "
                                                      "('papierkram akten sync' gelaufen?)"))
        report.problems += [ArchiveProblem("fassung", path, f"fassung_von {main[:8]}… {reason}")
                            for path, main, reason in ArchiveRepository(db).invalid_versions()]
        report.documents = self._count()

    def _count(self) -> int:
        return self.ctx.database.query_one("SELECT count(*) AS n FROM document")["n"]
