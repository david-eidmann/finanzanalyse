"""A folder tree as IntakeSources ('papierkram dokumente intake <ordner>...').

The tree is walked in name order without following symbolic links or junctions (counted in the
notes, each one an entry of the list 'nicht aufgenommen', not entered). Files the type table wants (FileTypes: documents and ZIP archives) become sources
of origin FILE that stay where they are (remove_after False) and carry Provenance.file; everything
else is counted per extension - left out on purpose or not supported - and only hashed for the list. Names the store ignores (temp_*, dot files,
desktop.ini, Thumbs.db) are passed over.

Excluded (counted, folders not entered): a path component or the relative posix path matching
[ordner] ausschluss of regeln/archivquellen.toml or a --ohne pattern (SourceRules.is_excluded).
The data dir itself is never entered (its raw bank files, database and archive are no documents);
a folder that is or lies inside the data dir - the inbox, the archive or anything else there - is
refused (IntakeError): the inbox has its own way in, and what is archived is not taken in twice.

Boilerplate (shop AGB, Widerruf, Datenschutz by file name, [beipack] of regeln/archivquellen.toml;
None: --mit-beipack) is not taken; its paths are collected in `left_out` for the report.

Nothing here writes, moves or opens a document: reading the tree is listing and stat() only."""
from __future__ import annotations

import logging
from pathlib import Path

from ...core.data_dir import DataDir
from ..notfiled.not_filed_entry import NotFiledEntry
from .boilerplate_names import BoilerplateNames
from .folder_walk import FolderWalk
from .intake_error import IntakeError
from .intake_presets import IntakePresets
from .intake_source import IntakeSource
from .source_location import SourceLocation
from .source_rules import SourceRules

log = logging.getLogger("papierkram.documents.intake")


class FolderSources:
    def __init__(self, data_dir: DataDir, rules: SourceRules, presets: IntakePresets | None = None,
                 local: bool = False, excluded: tuple[str, ...] = (),
                 boilerplate: BoilerplateNames | None = None, quick_inbox: Path | None = None):
        self.data_dir = data_dir
        self.rules = rules
        self.presets = presets or IntakePresets()
        self.local = local
        self.excluded = tuple(excluded)
        self.boilerplate = boilerplate
        self.left_out: list[str] = []                  # boilerplate files not taken (paths)
        self.location = SourceLocation(data_dir, quick_inbox)
        self.notes: list[str] = []
        self.not_filed: list[NotFiledEntry] = []       # entries of the list 'nicht aufgenommen' (FolderWalk)

    def sources(self, folder: Path) -> list[IntakeSource]:
        walk = FolderWalk(self, self.check(folder))
        walk.run()
        self.notes.append(walk.note())
        self.left_out += walk.boilerplate
        self.not_filed += walk.not_filed
        return walk.sources

    def check(self, folder: Path) -> Path:
        """the folder when it may be walked; IntakeError otherwise (not found, inside the data dir) -
        the caller checks every path before the first walk (SourceCollector.paths)"""
        folder = Path(folder)
        if not folder.is_dir():
            raise IntakeError(f"{folder}: Ordner nicht gefunden")
        for target, what in ((self.data_dir.inbox, "im Eingang daten/inbox/ (dafür 'papierkram dokumente intake' "
                                                    "ohne Pfade)"),
                             *(((self.location.quick_inbox, "im Eingang (dafür 'papierkram eingang')"),)
                               if self.location.quick_inbox is not None else ()),
                             (self.data_dir.documents, "im Archiv"),
                             (self.data_dir.root, "im Datenordner (Bankdateien, Datenbank)")):
            if self.location.folder_within(folder, target):
                raise IntakeError(f"{folder}: liegt {what} - als Ordner nicht einlesbar")
        return folder

