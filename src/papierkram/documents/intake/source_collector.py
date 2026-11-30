"""Turns 'where from' into IntakeSources: the drop zone daten/inbox/dokumente/ (API) and its
sub-folder lokal/ (never to the API), both moved; or explicit files, copied - unless they lie in the
drop zone (moved, lokal/ stays local) or are a mail extract with its JSON (moved, JSON removed).
A given file anywhere below lokal/ (any depth) is local; a file inside the archive
(daten/dokumente/) is refused (SourceLocation).

A folder given as a path is walked by FolderSources (paths); for 'akten add' (file) a folder stays
an error. Boilerplate names ([beipack], BoilerplateNames) are left out of a folder walk only - into
`boilerplate` for the report -, never of a file given by name or of the drop zone.

Ignored as in the store: temp_* (a copy still running), dot files, desktop.ini, Thumbs.db - not read;
in the drop zone and lokal/ temp_* and dot names get an entry of the list 'nicht aufgenommen'
(IgnoredNameEntry), desktop.ini and Thumbs.db stay silent. Other sub-folders of the drop zone are not
read but named in the notes and listed.

Explicit paths are all checked before the first folder is walked (a folder inside the data dir, a
file inside the archive): a refused path stops the run before anything was looked at, so no entry
of the list is collected and then lost.

For 'papierkram eingang' two more inboxes, moved like the drop zone: the files directly in daten/inbox/
(bank_inbox - what the bank import did not take) and Gunnar's quick inbox (quick, core/quick_inbox.py):
the files directly in it and every file below its lokal/ at any depth (local); its other sub-folders and
every link in it are named, not read.

Every source carries its provenance: drop zone (and lokal/), the other inboxes -> Provenance.inbox, an explicit file ->
Provenance.file, a mail extract -> the mail of its JSON (MailInboxItem.provenance). A file that does
not exist gets none here; the intake names it as missing."""
from __future__ import annotations

import dataclasses
import logging
import os
from pathlib import Path

from ...core.data_dir import DataDir
from ...core.quick_inbox import QuickInbox
from ..archive.document_store import DocumentStore
from ..archive.provenance import Provenance
from ..documents_error import DocumentsError
from ..mail_inbox_item import MailInboxItem
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from ..transcription.transcription_hints import TranscriptionHints
from .intake_error import IntakeError
from .intake_presets import IntakePresets
from .boilerplate_names import BoilerplateNames
from .folder_sources import FolderSources
from .ignored_name_entry import IgnoredNameEntry
from .intake_source import IntakeSource
from .source_location import SourceLocation
from .source_rules import SourceRules

log = logging.getLogger("papierkram.documents.intake")


class SourceCollector:
    MAIL_DIR = "mail"

    SUBFOLDER_TEXT = "Unterordner werden nicht gelesen - Dateien direkt in den Eingang (oder nach lokal/) legen"
    LINK_TEXT = "Verknüpfung nicht verfolgt - die Dateien selbst in den Eingang legen"

    def __init__(self, data_dir: DataDir, presets: IntakePresets | None = None, local: bool = False,
                 quick_inbox: Path | None = None):
        """quick_inbox: Gunnar's quick inbox (AppContext.quick_inbox) - its lokal/ is local at any depth"""
        self.data_dir = data_dir
        self.presets = presets or IntakePresets()
        self.local = local
        self.quick_inbox = Path(quick_inbox) if quick_inbox is not None else None
        self.location = SourceLocation(data_dir, self.quick_inbox)
        self.notes: list[str] = []
        self.boilerplate: list[str] = []          # files left out as Beipack (folder walks, mail attachments)
        # entries of the list 'nicht aufgenommen' left out before the intake (folder walks, drop-zone
        # sub-folders, mail attachments) - the caller hands them to Intake.run(left_out=...)
        self.not_filed: list[NotFiledEntry] = []

    @property
    def zone(self) -> Path:
        return self.data_dir.documents_inbox

    @property
    def local_zone(self) -> Path:
        return self.data_dir.documents_inbox_local

    def ensure_zone(self) -> None:
        """the intake creates both folders on its first run"""
        self.local_zone.mkdir(parents=True, exist_ok=True)

    # --- drop zone -----------------------------------------------------------------------------------
    def drop_zone(self) -> list[IntakeSource]:
        sources = []
        for folder, local in ((self.zone, self.local), (self.local_zone, True)):
            sources += self._zone_files(folder, local, read_folders=(self.local_zone,))
        return sources

    # --- the other inboxes ('papierkram eingang') ----------------------------------------------------
    def bank_inbox(self) -> list[IntakeSource]:
        """the files directly in daten/inbox/ (the bank import's drop zone), moved like the drop zone's; its
        sub-folders are other inboxes (dokumente/, mail/, the run folders) and are not named"""
        return self._zone_files(self.data_dir.inbox, self.local, name_folders=False)

    def quick(self) -> list[IntakeSource]:
        """Gunnar's quick inbox (core/quick_inbox.py): the files directly in it and every file below its
        lokal/ at any depth (local, never to the API); other sub-folders are named and not read, links
        (symlinks, junctions) are named and never followed. All moved like the drop zone's. Nothing when
        there is no quick inbox or the folder does not exist"""
        if self.quick_inbox is None:
            return []
        local_zone = QuickInbox.local(self.quick_inbox)
        if self._is_link(self.quick_inbox):
            self._name_folder(self.quick_inbox, self.LINK_TEXT)
            return []
        sources = self._zone_files(self.quick_inbox, self.local, read_folders=(local_zone,), links=True)
        if local_zone.is_dir() and not self._is_link(local_zone):
            sources += self._local_tree(local_zone)
        return sources

    def _local_tree(self, folder: Path) -> list[IntakeSource]:
        """the files of a lokal/ folder of the quick inbox and of all its sub-folders (links not followed)"""
        sources = self._zone_files(folder, True, name_folders=False, links=True)
        for entry in sorted(folder.iterdir()):
            if DocumentStore.is_ignored(entry.name) or self._is_link(entry) or not entry.is_dir():
                continue
            sources += self._local_tree(entry)
        return sources

    def _zone_files(self, folder: Path, local: bool, read_folders: tuple[Path, ...] = (),
                    name_folders: bool = True, links: bool = False) -> list[IntakeSource]:
        """the files directly in an inbox folder, as moved sources; ignored names get their entry of the
        list; a sub-folder not in read_folders is named as not read (name_folders); links: every link
        (file or folder) is named and not read (the quick inbox)"""
        sources = []
        if not folder.is_dir():
            return sources
        for entry in sorted(folder.iterdir()):
            if DocumentStore.is_ignored(entry.name):
                ignored = IgnoredNameEntry.of(entry, self._provenance(entry, Provenance.inbox, entry.is_dir()))
                if ignored is not None:
                    self.not_filed.append(ignored)
                continue
            if links and self._is_link(entry):
                self._name_folder(entry, self.LINK_TEXT)
                continue
            if entry.is_dir():
                if name_folders and not any(self._same_dir(entry, f) for f in read_folders):
                    self._name_folder(entry, self.SUBFOLDER_TEXT)
                continue
            sources.append(self._zone_source(entry, local))
        return sources

    @staticmethod
    def _same_dir(a: Path, b: Path) -> bool:
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False

    def _name_folder(self, entry: Path, text: str) -> None:
        self.notes.append(f"{self._shown(entry)}/: {text}")
        self.not_filed.append(NotFiledEntry.folder(entry, NotFiledReason.FOLDER_PATTERN, text,
                                                   self._provenance(entry, Provenance.inbox, True)))

    @staticmethod
    def _is_link(path: Path) -> bool:
        try:
            return path.is_symlink() or path.is_junction()
        except OSError:
            return True         # cannot tell: not followed

    def _zone_source(self, path: Path, local: bool) -> IntakeSource:
        in_local_zone = self.location.in_local_zone(path)
        origin = IntakeSource.LOCAL_ZONE if in_local_zone else IntakeSource.DROP_ZONE
        return IntakeSource(path, origin, local=local or in_local_zone, remove_after=True, presets=self.presets,
                            provenance=self._provenance(path, Provenance.inbox))

    # --- explicit paths ------------------------------------------------------------------------------
    def paths(self, paths: list[str], rules: SourceRules, excluded: tuple[str, ...] = (),
              boilerplate: BoilerplateNames | None = None) -> list[IntakeSource]:
        """files and folders in the order given; a folder is walked (FolderSources), its note goes
        into the notes; boilerplate (None: --mit-beipack) is left out of the walk, never of a file.
        Every path is checked (FolderSources.check, file) before the first walk"""
        folders = FolderSources(self.data_dir, rules, self.presets, local=self.local, excluded=excluded,
                                boilerplate=boilerplate, quick_inbox=self.quick_inbox)
        checked: list[Path | IntakeSource] = []          # a folder to walk or a file's source
        for text in paths:
            if Path(text).is_dir():
                checked.append(folders.check(Path(text)))
            else:
                checked += self.files([text])
        sources: list[IntakeSource] = []
        for item in checked:
            sources += [item] if isinstance(item, IntakeSource) else folders.sources(item)
        self.notes += folders.notes
        self.boilerplate += folders.left_out
        self.not_filed += folders.not_filed
        return sources

    def files(self, paths: list[str], move: bool = False) -> list[IntakeSource]:
        """explicit paths; move: delete the source after storing (akten add --verschieben)"""
        return [self.file(Path(p), move) for p in paths]

    def file(self, path: Path, move: bool = False, hints: TranscriptionHints | None = None) -> IntakeSource:
        path = Path(path)
        if path.is_dir():
            raise DocumentsError(f"{path}: ist ein Ordner - Dateien angeben (ohne Pfade: der Eingang)")
        resolved = path.resolve()
        if self.location.in_archive(path):
            raise IntakeError(f"{path.name}: liegt schon im Archiv ({self._shown(resolved)}) - nicht noch einmal "
                              "ablegen; einer Akte zuordnen mit 'papierkram dokumente akte <id> <bereich/akte>', "
                              "Schlagworte mit 'papierkram dokumente tag add <id> <tag>'")
        local_zone = self.location.in_local_zone(path)
        if self.location.is_zone_child(path):
            source = self._zone_source(resolved, self.local or local_zone)
            return source if hints is None else self._with_hints(source, hints)
        if local_zone:      # deeper below lokal/: local whatever the flags say
            return IntakeSource(path, IntakeSource.LOCAL_ZONE, local=True, remove_after=move,
                                hints=hints or TranscriptionHints(), presets=self.presets,
                                provenance=self._provenance(path, Provenance.inbox), explicit_move=move)
        if self._in_mail_inbox(resolved) and MailInboxItem.sidecar_of(resolved).is_file():
            return self.mail(MailInboxItem.load(resolved), hints)
        return IntakeSource(path, IntakeSource.FILE, local=self.local, remove_after=move,
                            hints=hints or TranscriptionHints(), presets=self.presets,
                            provenance=self._provenance(path, Provenance.file), explicit_move=move)

    def mail(self, item: MailInboxItem, hints: TranscriptionHints | None = None) -> IntakeSource:
        """a mail extract: hints from its JSON (given hints win), moved, JSON removed afterwards"""
        given = hints or TranscriptionHints()
        merged = TranscriptionHints(date=given.date or item.date, title=given.title or item.title_hint(),
                                    sender=given.sender, tags=given.tags, note=given.note or item.note())
        return IntakeSource(item.file, IntakeSource.MAIL, local=self.local, remove_after=True,
                            original_name=Path(item.original_name).name if item.original_name else "",
                            hints=merged, presets=self.presets, mail_item=item, provenance=item.provenance(),
                            boilerplate_applies=True)

    @staticmethod
    def _provenance(path: Path, make, folder: bool = False) -> Provenance | None:
        """None for a missing file (or a folder whose time cannot be read: folder=True)"""
        if folder:
            try:
                return make(path)
            except DocumentsError:
                return None
        return make(path) if path.is_file() else None

    def _in_mail_inbox(self, path: Path) -> bool:
        return (self.data_dir.inbox / self.MAIL_DIR).resolve() in path.parents

    @staticmethod
    def _with_hints(source: IntakeSource, hints: TranscriptionHints) -> IntakeSource:
        return dataclasses.replace(source, hints=hints)

    def _shown(self, path: Path) -> str:
        try:
            return path.relative_to(self.data_dir.root).as_posix()
        except ValueError:
            return str(path)
