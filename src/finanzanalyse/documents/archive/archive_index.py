"""The archive index in the DB, built from the sidecars (design section 4). Two operations with the
same result:

- rebuild(): clear the index tables and read every sidecar ('finanz dokumente reindex');
- refresh(): hash every sidecar, re-read only new or changed ones, drop rows whose sidecar is gone
  (called at the start of every reading command, so hand edits are picked up).

Both re-point document_link rows whose path is gone (via the sha256) and report what is out of
order; the run continues. rebuild(check_originals=True) also re-hashes every original against its
id ('reindex --pruefen')."""
from __future__ import annotations

import logging

from ...contracts.repository import ContractRepository
from ...core.file_hash import FileHash
from ..repository import DocumentRepository
from .archive_index_tables import ArchiveIndexTables
from .archive_problem import ArchiveProblem
from .document_store import DocumentStore
from .index_report import IndexReport
from .store_slot import StoreSlot

log = logging.getLogger("finanzanalyse.documents.archive.index")


class ArchiveIndex:
    def __init__(self, ctx):
        self.ctx = ctx
        self.store = DocumentStore(ctx.data_dir)

    def rebuild(self, check_originals: bool = False) -> IndexReport:
        db = self.ctx.database
        tables = ArchiveIndexTables(db)
        report = IndexReport(problems=list(self.store.listing().problems))
        with db.transaction():
            before = set(tables.known())
            tables.clear()
            indexed = set()
            for item in self.store.walk():
                if not item.ok:
                    report.problems.append(item.problem)
                    continue
                tables.insert(item.document, item.slot.size_bytes)
                indexed.add(item.slot.index_path)
                if check_originals and FileHash.sha256(item.slot.original_path) != item.sha256:
                    report.problems.append(ArchiveProblem("inhalt", item.slot.index_path,
                                                          f"Hash weicht von id {item.sha256[:8]}… ab"))
            report.read = len(indexed)
            report.removed = len(before - indexed)
            self._finish(report)
        log.info("dokumente reindex: %s", report.summary())
        return report

    def refresh(self, quiet: bool = False) -> IndexReport:
        """quiet: no console text (machine-readable output follows); otherwise one warning line
        when something is out of order ('finanz dokumente reindex' shows it in full)"""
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
            for item in items:
                if not item.ok:
                    report.problems.append(item.problem)
                elif item.document is not None:
                    tables.insert(item.document, item.slot.size_bytes)
                    report.read += 1
            report.removed = len(set(known) - {i.slot.index_path for i in items if i.ok})
            self._finish(report)
        if report.read or report.removed:
            log.info("dokumente refresh: %s", report.summary())
        if report.problems and not quiet:
            self.ctx.output.warn(f"{len(report.problems)} Problem(e) im Dokumentenarchiv - "
                                 "'finanz dokumente reindex' zeigt sie.")
        return report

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
                                                      "('finanz akten sync' gelaufen?)"))
        report.documents = db.query_one("SELECT count(*) AS n FROM document")["n"]
