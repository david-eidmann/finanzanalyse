"""Imports one depot export: parse, check, copy the raw file unchanged, store snapshot and positions."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.data_dir import DataDir
from ..core.file_hash import FileHash
from ..db.database import Database
from .depot_consistency_check import DepotConsistencyCheck
from .depot_errors import DepotImportError
from .depot_export_parser import DepotExportParser
from .import_result import ImportResult
from .repository import DepotRepository

log = logging.getLogger("finanzanalyse.depot.import")


class DepotImporter:
    def __init__(self, db: Database, data_dir: DataDir):
        self.db = db
        self.data_dir = data_dir
        self.repo = DepotRepository(db)
        self.parser = DepotExportParser()
        self.check = DepotConsistencyCheck()

    def import_file(self, path: Path | str) -> ImportResult:
        path = Path(path)
        if not path.is_file():
            raise DepotImportError(f"Datei {path} nicht gefunden")
        export = self.parser.parse_file(path)
        self.check.verify(export)
        sha = FileHash.sha256(path)
        known = self.repo.import_file_by_sha(sha)
        if known is not None:
            log.info("%s already imported (import_file %s)", path.name, known["id"])
            return ImportResult(path.name, export.depot_number, export.exported_at, len(export.positions), False)

        with self.db.transaction():
            account = self.repo.account_for(export)
            if self.repo.snapshot_at(account["id"], export.exported_at) is not None:
                raise DepotImportError(f"{path.name}: für Depot {export.depot_number} gibt es schon einen "
                                       f"Stand vom {export.exported_at} aus einer anderen Datei")
            stored_rel = f"bank/{account['storage_key']}/{path.name}"
            target = self.data_dir.root / stored_rel
            if target.exists() and FileHash.sha256(target) != sha:
                raise DepotImportError(f"{path.name}: unter {stored_rel} liegt schon eine andere Datei "
                                       "gleichen Namens")
            AtomicWriter(target).copy_from(path)
            file_id = self.repo.insert_import_file(sha, account["id"], path.name, stored_rel,
                                                   path.stat().st_size, export, DepotExportParser.FORMAT_ID)
            self.repo.insert_snapshot(account["id"], file_id, export)
        log.info("imported %s: depot %s, %d positions", path.name, export.depot_number, len(export.positions))
        return ImportResult(path.name, export.depot_number, export.exported_at, len(export.positions), True)
