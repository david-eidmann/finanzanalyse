"""Walks akten/ (layout: docs/akten.md) and reports everything that is not where it belongs.

akten/<bereich>/<akte>/ holds akte.toml, *.md notes and dokumente/ (flat); akten/_unsortiert/
holds documents without an Akte. Helper files (.gitkeep, desktop.ini, Thumbs.db, dot files) and
half-written temp_* files are ignored. Every document file is hashed (duplicates by SHA-256)."""
from __future__ import annotations

import logging
from pathlib import Path

from ..contracts.akte_layout import AkteLayout
from ..contracts.akte_toml_reader import AkteTomlReader
from ..core.file_hash import FileHash
from .akten_root import AktenRoot
from .document_name import DocumentName
from .scanned_file import ScannedFile
from .sync_problem import SyncProblem
from .tree_scan import TreeScan

log = logging.getLogger("finanzanalyse.documents.scan")


class AkteTreeScanner:
    IGNORED = {".gitkeep", "desktop.ini", "thumbs.db", ".ds_store"}

    def __init__(self, root: AktenRoot):
        self.root = root

    def scan(self) -> TreeScan:
        result = TreeScan()
        for entry in self._entries(self.root.path):
            if entry.is_file():
                if entry.suffix.lower() != ".md":
                    self._misplaced(result, entry, "Datei direkt in akten/ - in eine Akte oder nach _unsortiert/")
            elif entry.name == AkteLayout.UNSORTED:
                self._scan_documents(result, entry, None)
            elif entry.name in AkteLayout.AREAS:
                self._scan_area(result, entry)
            else:
                result.problems.append(SyncProblem("ordner", self._rel(entry),
                                                   f"kein Bereich (erlaubt: {', '.join(AkteLayout.AREAS)})"))
        log.info("scanned %s: %d Akten, %d files, %d problems", self.root.path, len(result.akten),
                 len(result.files), len(result.problems))
        return result

    def _scan_area(self, result: TreeScan, area_dir: Path) -> None:
        for entry in self._entries(area_dir):
            if entry.is_file():
                self._misplaced(result, entry, "Datei direkt im Bereich - in eine Akte (dokumente/)")
                continue
            key = f"{area_dir.name}/{entry.name}"
            try:
                AkteLayout.check_key(key)
            except ValueError as e:
                result.problems.append(SyncProblem("ordner", self._rel(entry), str(e)))
                continue
            self._scan_akte(result, key, entry)

    def _scan_akte(self, result: TreeScan, key: str, akte_dir: Path) -> None:
        toml = akte_dir / AkteTomlReader.FILE_NAME
        result.akten[key] = toml if toml.is_file() else None
        if not toml.is_file():
            result.problems.append(SyncProblem("ohne_akte_toml", key,
                                               f"'finanz akten new {key}' legt die Vorlage an"))
        for entry in self._entries(akte_dir):
            if entry.is_dir() and entry.name == AkteLayout.DOCS_DIR:
                self._scan_documents(result, entry, key)
            elif entry.is_dir():
                result.problems.append(SyncProblem("ordner", self._rel(entry),
                                                   "in einer Akte gibt es nur dokumente/"))
            elif entry.name != AkteTomlReader.FILE_NAME and entry.suffix.lower() != ".md":
                self._misplaced(result, entry, "Dokumente gehören nach dokumente/")

    def _scan_documents(self, result: TreeScan, folder: Path, akte_key: str | None) -> None:
        for entry in self._entries(folder):
            if entry.is_dir():
                result.problems.append(SyncProblem("ordner", self._rel(entry),
                                                   "Unterordner werden nicht gelesen - Dateien flach ablegen"))
                continue
            name = None
            try:
                name = DocumentName.parse(entry.name)
            except ValueError as e:
                result.problems.append(SyncProblem("name", self._rel(entry), str(e)))
            result.files.append(ScannedFile(entry, self._rel(entry), FileHash.sha256(entry),
                                            entry.stat().st_size, akte_key, name))

    def _misplaced(self, result: TreeScan, file: Path, text: str) -> None:
        result.problems.append(SyncProblem("fehl_abgelegt", self._rel(file), text))

    def _rel(self, path: Path) -> str:
        return self.root.index_path(path)

    def _entries(self, folder: Path) -> list[Path]:
        return sorted(p for p in folder.iterdir()
                      if p.name.lower() not in self.IGNORED and not p.name.startswith(".")
                      and not p.name.startswith("temp_"))
