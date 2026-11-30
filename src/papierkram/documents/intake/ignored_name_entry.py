"""The entry of the list 'nicht aufgenommen' for a name the store ignores (IgnoredFileName) in a folder
that is read entry by entry - the drop zone and lokal/ (SourceCollector), the takeover folders
(TakeoverScanner): temp_* and dot names are listed ('ordnermuster', a folder once, type 'ordner'),
not read; the helper files that are never paper (desktop.ini, Thumbs.db, .gitkeep, .DS_Store - the
set of AkteTreeScanner) stay silent. The folder walk lists its ignored names itself, with its counts
(FolderWalk)."""
from __future__ import annotations

from pathlib import Path

from ...core.ignored_file_name import IgnoredFileName
from ..akte_tree_scanner import AkteTreeScanner
from ..archive.provenance import Provenance
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason


class IgnoredNameEntry:
    TEXT = ("ignoriert (versteckt oder temp_*) - nicht gelesen; ohne Punkt bzw. 'temp_' am Anfang umbenennen, "
            "dann nimmt der nächste Lauf es mit")

    @classmethod
    def of(cls, path: Path, provenance: Provenance | None) -> NotFiledEntry | None:
        """None for a name that is not ignored or one of the silent helper files; provenance None: the
        path (NotFiledEntry.place)"""
        name = Path(path).name
        if not IgnoredFileName.is_ignored(name) or name.casefold() in AkteTreeScanner.IGNORED:
            return None
        if Path(path).is_dir():
            return NotFiledEntry.folder(path, NotFiledReason.FOLDER_PATTERN, cls.TEXT, provenance)
        return NotFiledEntry.of_path(provenance, path, NotFiledReason.FOLDER_PATTERN, cls.TEXT)
