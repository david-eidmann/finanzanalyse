"""'finanz akten sync': rebuilds the index tables (contract, contract_payee, contract_premium,
contract_note, document) from akten/ in one transaction.

The index is thrown away and written anew, so the result depends only on the tree: emptying the
tables and syncing again gives the same index. Truth tables are never emptied: document_link rows
whose file was renamed or moved are re-pointed via SHA-256, contract_transaction rows keep their
akte_key (an Akte that vanished is reported). A broken akte.toml aborts the sync (AkteTomlError,
the old index stays); naming violations, duplicates and misplaced files are reported and the
affected files are left out of the index."""
from __future__ import annotations

import logging

from ..contracts.akte_layout import AkteLayout
from ..contracts.akte_record import AkteRecord
from ..contracts.akte_toml_reader import AkteTomlReader
from ..contracts.repository import ContractRepository
from ..db.database import Database
from .akte_tree_scanner import AkteTreeScanner
from .akten_root import AktenRoot
from .indexed_document import IndexedDocument
from .repository import DocumentRepository
from .sync_problem import SyncProblem
from .sync_report import SyncReport
from .tree_scan import TreeScan

log = logging.getLogger("finanzanalyse.documents.sync")


class AktenSync:
    def __init__(self, db: Database, root: AktenRoot):
        self.db = db
        self.root = root
        self.contracts = ContractRepository(db)
        self.documents = DocumentRepository(db)

    def run(self) -> SyncReport:
        scan = AkteTreeScanner(self.root.require()).scan()
        records = self._records(scan)            # raises on a broken akte.toml, before any write
        report = SyncReport(problems=list(scan.problems))
        report.problems += self._duplicates(scan)
        report.problems += self._dangling_references(records, scan)
        with self.db.transaction():
            self.documents.clear()
            self.contracts.clear()
            for record in records:
                self.contracts.insert(record)
            for f in scan.documents:
                self.documents.insert(IndexedDocument(f.index_path, f.sha256, f.akte_key, f.name.date,
                                                      f.name.kind, f.name.title, f.size))
            report.links_reattached, unresolved = self.documents.reattach_links()
            report.problems += [SyncProblem("verknuepfung", p, "Dokument einer Buchungs-Verknüpfung fehlt "
                                            "(weder Pfad noch Inhalt im Baum)") for p in unresolved]
            report.problems += [SyncProblem("verknuepfung", k, "Buchungen sind dieser Akte zugeordnet, "
                                            "die Akte gibt es nicht mehr") for k in self.contracts.orphaned_link_keys()]
        report.akten = len(records)
        report.akten_with_toml = sum(1 for r in records if r.has_toml)
        report.documents = len(scan.documents)
        report.unsorted = sum(1 for f in scan.documents if f.akte_key is None)
        log.info("akten sync: %s", report.summary())
        return report

    @staticmethod
    def _records(scan: TreeScan) -> list[AkteRecord]:
        reader = AkteTomlReader()
        records = []
        for key, toml in sorted(scan.akten.items()):
            if toml is None:
                records.append(AkteRecord(akte_key=key, title=key.split("/", 1)[1]))
            else:
                records.append(reader.read(toml, key))
        return records

    @staticmethod
    def _duplicates(scan: TreeScan) -> list[SyncProblem]:
        by_sha: dict[str, list[str]] = {}
        for f in scan.files:
            by_sha.setdefault(f.sha256, []).append(f.index_path)
        return [SyncProblem("doppelt", paths[0], "gleicher Inhalt wie " + ", ".join(paths[1:]))
                for paths in by_sha.values() if len(paths) > 1]

    @staticmethod
    def _dangling_references(records: list[AkteRecord], scan: TreeScan) -> list[SyncProblem]:
        present = {f.index_path for f in scan.documents}
        problems = []
        for r in records:
            names = [p.source_document for p in r.premiums] + [n.source_document for n in r.notes]
            for name in sorted({n for n in names if n}):
                if AkteLayout.document_path(r.akte_key, name) not in present:
                    problems.append(SyncProblem("verweis", r.akte_key, f"quelle {name!r} liegt nicht in dokumente/"))
        return problems
