"""Files a document into an Akte under its scheme name ('finanz akten add').

The copy is written atomically and checked by SHA-256 before a move deletes the source. The same
content anywhere in akten/ is refused (no duplicates); a different file that would get the same
name gets '-2', '-3', ... at the end of the title."""
from __future__ import annotations

import logging
from pathlib import Path

from ..contracts.akte_layout import AkteLayout
from ..core.atomic_writer import AtomicWriter
from ..core.file_hash import FileHash
from .akte_tree_scanner import AkteTreeScanner
from .akten_root import AktenRoot
from .document_name import DocumentName
from .documents_error import DocumentsError
from .title_slug import TitleSlug

log = logging.getLogger("finanzanalyse.documents.filer")


class DocumentFiler:
    MAX_SUFFIX = 99

    def __init__(self, root: AktenRoot):
        self.root = root

    def target_dir(self, akte_key: str) -> Path:
        if akte_key == AkteLayout.UNSORTED:
            return self.root.unsorted_dir
        try:
            key = AkteLayout.check_key(akte_key)
        except ValueError as e:
            raise DocumentsError(str(e)) from None
        if not self.root.akte_dir(key).is_dir():
            raise DocumentsError(f"Akte {key} gibt es nicht - zuerst 'finanz akten new {key}'")
        return self.root.docs_dir(key)

    def file(self, source: Path, akte_key: str, name: DocumentName, move: bool = False) -> Path:
        source = Path(source)
        if not source.is_file():
            raise DocumentsError(f"{source}: Datei nicht gefunden")
        folder = self.target_dir(akte_key)
        sha = FileHash.sha256(source)
        existing = self._same_content(sha)
        if existing:
            raise DocumentsError(f"{source.name}: gleicher Inhalt liegt schon als {existing}")
        target = folder / self._free_name(folder, name).file_name
        AtomicWriter(target).copy_from(source)
        if FileHash.sha256(target) != sha:
            target.unlink()
            raise DocumentsError(f"{target}: Kopie weicht vom Original ab - nichts verschoben")
        if move:
            source.unlink()
        log.info("filed %s -> %s (%s)", source, target, "moved" if move else "copied")
        return target

    def _free_name(self, folder: Path, name: DocumentName) -> DocumentName:
        candidate = name
        for n in range(2, self.MAX_SUFFIX + 1):
            if not (folder / candidate.file_name).exists():
                return candidate
            suffix = f"-{n}"
            candidate = name.with_title(name.title[:TitleSlug.MAX_LENGTH - len(suffix)].rstrip("-") + suffix)
        raise DocumentsError(f"{folder}: zu viele Dateien namens {name.file_name}")

    def _same_content(self, sha: str) -> str | None:
        if not self.root.path.is_dir():
            return None
        for f in AkteTreeScanner(self.root).scan().files:
            if f.sha256 == sha:
                return f.index_path
        return None
