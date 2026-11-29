"""'finanz akten sync': rebuilds the contract index (contract, contract_payee, contract_premium,
contract_note) from akten/ and refreshes the archive index (ArchiveIndex), in one transaction.

The contract index is thrown away and written anew, so it depends only on the tree. The documents
of an Akte are the archive documents whose sidecar lists it; akten/ itself holds only akte.toml and
notes. Truth tables are never emptied: document_link rows are re-pointed via SHA-256 by the archive
refresh, contract_transaction rows keep their akte_key (an Akte that vanished is reported). A broken
akte.toml aborts the sync (AkteTomlError, the old index stays). Reported, the run goes on: misplaced
files and folders, Akten without akte.toml, a quelle that names no document of its Akte, documents
naming an unknown Akte, links into the void. The former document folders (dokumente/, _unsortiert/)
are migration hints: which files the archive already holds and which still wait for
'finanz dokumente uebernehmen'."""
from __future__ import annotations

import logging

from ..contracts.akte_record import AkteRecord
from ..contracts.akte_toml_reader import AkteTomlReader
from ..contracts.repository import ContractRepository
from .akte_documents import AkteDocuments
from .akte_tree_scanner import AkteTreeScanner
from .akten_root import AktenRoot
from .archive.archive_index import ArchiveIndex
from .archive.archive_repository import ArchiveRepository
from .archive.index_report import IndexReport
from .legacy_folder import LegacyFolder
from .sync_problem import SyncProblem
from .sync_report import SyncReport
from .tree_scan import TreeScan

log = logging.getLogger("finanzanalyse.documents.sync")


class AktenSync:
    ARCHIVE_KINDS = ("akte", "verknuepfung")   # archive problems that concern the Akten

    def __init__(self, ctx, root: AktenRoot):
        self.ctx = ctx
        self.db = ctx.database
        self.root = root
        self.contracts = ContractRepository(self.db)

    def run(self) -> SyncReport:
        scan = AkteTreeScanner(self.root.require()).scan()
        records = self._records(scan)            # raises on a broken akte.toml, before any write
        report = SyncReport(problems=list(scan.problems))
        with self.db.transaction():
            self.contracts.clear()
            for record in records:
                self.contracts.insert(record)
            archive = ArchiveIndex(self.ctx).refresh(quiet=True)   # after the contracts: checks Akte keys
            report.problems += [SyncProblem("verknuepfung", k, "Buchungen sind dieser Akte zugeordnet, "
                                            "die Akte gibt es nicht mehr") for k in self.contracts.orphaned_link_keys()]
        self._take_archive(report, archive)
        documents = AkteDocuments.by_akte(self.db)
        report.problems += self._dangling_references(records, documents)
        report.legacy = self._legacy(scan)
        report.akten = len(records)
        report.akten_with_toml = sum(1 for r in records if r.has_toml)
        report.documents_in_akten = len({d.sha256 for docs in documents.values() for d in docs.documents})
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

    def _take_archive(self, report: SyncReport, archive: IndexReport) -> None:
        report.documents = archive.documents
        report.links_reattached = archive.links_reattached
        for p in archive.problems:
            if p.kind in self.ARCHIVE_KINDS:
                report.problems.append(SyncProblem(p.kind, p.path, p.text))
            else:
                report.archive_problems += 1

    @staticmethod
    def _dangling_references(records: list[AkteRecord], documents: dict[str, AkteDocuments]) -> list[SyncProblem]:
        problems = []
        for r in records:
            docs = AkteDocuments.of(documents, r.akte_key)
            for name in r.source_documents():
                if docs.resolve(name) is None:
                    problems.append(SyncProblem("verweis", r.akte_key,
                                                f"quelle {name!r}: kein Dokument dieser Akte im Archiv "
                                                "(Dateiname oder Originalname)"))
        return problems

    def _legacy(self, scan: TreeScan) -> list[LegacyFolder]:
        repo = ArchiveRepository(self.db)
        folders: dict[str, list] = {}
        for f in scan.files:
            folders.setdefault(f.folder, []).append(f)
        result = []
        for folder, files in sorted(folders.items()):
            archived = sum(1 for f in files if repo.find_sha(f.sha256) is not None)
            result.append(LegacyFolder(folder, files[0].akte_key, archived, len(files) - archived))
        return result
