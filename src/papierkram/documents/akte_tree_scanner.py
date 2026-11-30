"""Walks akten/ (layout: docs/akten.md) and reports everything that is not where it belongs.

akten/<bereich>/<akte>/ holds akte.toml and *.md notes; the documents live in the archive
(daten/dokumente/, their sidecars name the Akten). The former document folders - dokumente/ in an
Akte and akten/_unsortiert/ - are legacy until they are removed from git: their files are hashed
and returned as legacy files (AktenSync tells which are already in the archive), never indexed and
never a problem. Helper files (.gitkeep, desktop.ini, Thumbs.db, dot files) and half-written temp_*
files are ignored."""
from __future__ import annotations

import logging
from pathlib import Path

from ..contracts.akte_layout import AkteLayout
from ..contracts.akte_toml_reader import AkteTomlReader
from ..core.file_hash import FileHash
from .akten_root import AktenRoot
from .scanned_file import ScannedFile
from .sync_problem import SyncProblem
from .tree_scan import TreeScan

log = logging.getLogger("papierkram.documents.scan")


class AkteTreeScanner:
    IGNORED = {".gitkeep", "desktop.ini", "thumbs.db", ".ds_store"}
    TO_ARCHIVE = "Dokumente gehören ins Archiv: 'papierkram dokumente intake <Datei>"

    def __init__(self, root: AktenRoot):
        self.root = root

    def scan(self) -> TreeScan:
        result = TreeScan()
        for entry in self._entries(self.root.path):
            if entry.is_file():
                if entry.suffix.lower() != ".md":
                    self._misplaced(result, entry, f"Datei direkt in akten/ - {self.TO_ARCHIVE} --akte <bereich>/<akte>'")
            elif entry.name == AkteLayout.UNSORTED:
                self._scan_legacy(result, entry, None)
            elif entry.name in AkteLayout.AREAS:
                self._scan_area(result, entry)
            else:
                result.problems.append(SyncProblem("ordner", self._rel(entry),
                                                   f"kein Bereich (erlaubt: {', '.join(AkteLayout.AREAS)})"))
        log.info("scanned %s: %d Akten, %d legacy files, %d problems", self.root.path, len(result.akten),
                 len(result.files), len(result.problems))
        return result

    def _scan_area(self, result: TreeScan, area_dir: Path) -> None:
        for entry in self._entries(area_dir):
            if entry.is_file():
                self._misplaced(result, entry, f"Datei direkt im Bereich - {self.TO_ARCHIVE} --akte <bereich>/<akte>'")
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
                                               f"'papierkram akten new {key}' legt die Vorlage an"))
        for entry in self._entries(akte_dir):
            if entry.is_dir() and entry.name == AkteLayout.DOCS_DIR:
                self._scan_legacy(result, entry, key)
            elif entry.is_dir():
                result.problems.append(SyncProblem("ordner", self._rel(entry),
                                                   "in einer Akte liegen nur akte.toml und *.md, keine Ordner"))
            elif entry.name != AkteTomlReader.FILE_NAME and entry.suffix.lower() != ".md":
                self._misplaced(result, entry, f"{self.TO_ARCHIVE} --akte {key}'")

    def _scan_legacy(self, result: TreeScan, folder: Path, akte_key: str | None, top: str | None = None) -> None:
        """a former document folder: every file below it (sub-folders included) is a legacy file"""
        top = top or self._rel(folder)
        for entry in self._entries(folder):
            if entry.is_dir():
                self._scan_legacy(result, entry, akte_key, top)
            else:
                result.files.append(ScannedFile(entry, self._rel(entry), FileHash.sha256(entry),
                                                entry.stat().st_size, akte_key, top))

    def _misplaced(self, result: TreeScan, file: Path, text: str) -> None:
        result.problems.append(SyncProblem("fehl_abgelegt", self._rel(file), text))

    def _rel(self, path: Path) -> str:
        return self.root.index_path(path)

    def _entries(self, folder: Path) -> list[Path]:
        return sorted(p for p in folder.iterdir()
                      if p.name.lower() not in self.IGNORED and not p.name.startswith(".")
                      and not p.name.startswith("temp_"))
