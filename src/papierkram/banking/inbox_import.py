"""'papierkram import --inbox': every file directly in daten/inbox/ is imported; it leaves the inbox
(deleted - the archive holds the identical copy) only after its import is committed. Files of a
format banking does not know stay where they are and are reported. So do PDFs that are no statement
(skipped): they are documents for the Akten module."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.data_dir import DataDir
from ..core.file_hash import FileHash
from .file_import_result import FileImportResult
from .import_service import ImportService

log = logging.getLogger("papierkram.banking.inbox")


class InboxImport:
    def __init__(self, data_dir: DataDir):
        self.data_dir = data_dir

    def waiting(self) -> list[Path]:
        """files in the inbox (no subfolders, no temp_ files of a running copy)"""
        inbox = self.data_dir.inbox
        if not inbox.is_dir():
            return []
        return sorted(p for p in inbox.iterdir() if p.is_file() and not p.name.startswith("temp_"))

    def run(self, service: ImportService) -> list[FileImportResult]:
        results = []
        for path in self.waiting():
            result = service.try_import(path)
            if result.stored:
                # the inbox file is the last original: it goes only if the archive holds the same bytes
                archived = service.store.absolute(result.stored_path)
                if not archived.is_file():
                    raise OSError(f"Archivkopie {result.stored_path} fehlt - {path} bleibt im Eingang")
                if FileHash.sha256(archived) != FileHash.sha256(path):
                    raise OSError(f"Archivkopie {result.stored_path} weicht von {path.name} ab - "
                                  "die Datei bleibt im Eingang")
                path.unlink()
                log.info("removed %s from the inbox (archived as %s)", path.name, result.stored_path)
            results.append(result)
        return results
