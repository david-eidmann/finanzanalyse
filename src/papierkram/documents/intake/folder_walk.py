"""One walk of a folder tree for FolderSources (see there): the document files as IntakeSources and
the counts of what was not read, for the note of this folder argument. Listing and stat() - only a
file of another type is read, to hash it for the list 'nicht aufgenommen'.

Nothing is left out silently (the data dir is never entered and only named in the note - intended):
a symbolic link or junction is not followed, counted and listed ('ordnermuster', type 'ordner', with
its target); an excluded entry counts per pattern with its folders and the files
below them (one '*_files' folder of 151 files is "1 Ordner, 151 Dateien"); names the store ignores
(dot folders like '.venv' that no pattern names, desktop.ini, Thumbs.db, temp_*) are counted the
same way as "ignoriert". The exclusion patterns are checked first, so '.venv' counts under its own
pattern of [ordner] ausschluss. A document file whose name is boilerplate (owner.boilerplate, None
with --mit-beipack) is listed in `boilerplate`, not taken; the intake report shows it as a group.

Besides the counts, every source left out becomes an entry of the list 'nicht aufgenommen'
(`not_filed`): a file the type table (FileTypes) does not want one by one (hashed when readable; a
type left out on purpose with its reason - 'keine_unterlage', 'bild' -, an unsupported one as
'dateityp'; the table's sentence with the hint as text), an excluded or
ignored file one by one (not read; 'ordnermuster'), an excluded folder ONCE with the count of its
files ('ordnermuster', type 'ordner'), a boilerplate file ('beipack'), a folder that cannot be
listed ('nicht_lesbar', type 'ordner').

A wanted file (a document type or a ZIP, which is unpacked later) becomes a source marked
boilerplate_applies (the boilerplate names apply to its ZIP members as well)."""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from ...core.file_hash import FileHash
from ..archive.document_store import DocumentStore
from ..archive.provenance import Provenance
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from .boilerplate_names import BoilerplateNames
from .intake_source import IntakeSource


class FolderWalk:
    IGNORED = "ignoriert (versteckt, temp_*, desktop.ini)"
    SHOWN_TYPES = 8

    def __init__(self, owner, root: Path):
        self.owner = owner
        self.root = root
        self.sources: list[IntakeSource] = []
        self.boilerplate: list[str] = []                 # document files left out as Beipack (BoilerplateNames)
        self.skipped: Counter[str] = Counter()            # extension -> files of an unsupported type
        self.left_out_types: Counter[str] = Counter()     # extension -> files of a type left out (no paper)
        self.excluded: Counter[str] = Counter()          # pattern -> files below / excluded files
        self.excluded_dirs: Counter[str] = Counter()     # pattern -> excluded folders
        self.links = 0
        self.unreadable: list[str] = []
        self.data_dir_skipped = False
        self.not_filed: list[NotFiledEntry] = []         # the list 'nicht aufgenommen' (see above)
        try:
            self._data_stat = os.stat(owner.data_dir.root)
        except OSError:
            self._data_stat = None

    def run(self) -> None:
        stack = [self.root]
        while stack:
            folder = stack.pop()
            try:
                with os.scandir(folder) as it:
                    entries = sorted(it, key=lambda e: e.name)
            except OSError as e:
                why = e.strerror or type(e).__name__
                self.unreadable.append(f"{self._relative(Path(folder))} ({why})")
                self.not_filed.append(NotFiledEntry.folder(Path(folder), NotFiledReason.UNREADABLE,
                                                           f"Ordner nicht lesbar ({why}) - seine Dateien wurden nicht gesehen"))
                continue
            subfolders = []
            for entry in entries:
                path = Path(entry.path)
                if entry.is_symlink() or self._is_junction(entry):
                    self.links += 1
                    self.not_filed.append(self._link_entry(path))
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    is_dir = False
                relative = self._relative(path)
                pattern = self.owner.rules.is_excluded(relative, self.owner.excluded)
                if pattern is None and DocumentStore.is_ignored(entry.name):
                    pattern = self.IGNORED
                if pattern is not None:
                    self._exclude(path, pattern, is_dir)
                    continue
                if is_dir:
                    if self._is_data_dir(path):
                        self.data_dir_skipped = True
                        continue
                    subfolders.append(path)
                    continue
                self._file(path)
            stack.extend(reversed(subfolders))      # name order, depth first

    @staticmethod
    def _size(path: Path) -> int | None:
        try:
            return path.stat().st_size
        except OSError:
            return None

    @staticmethod
    def _files_below(folder: Path) -> int:
        """the files below a folder left out (listing only, links not followed, unreadable parts skipped)"""
        return sum(len(files) for _, _, files in os.walk(folder, followlinks=False))

    def _exclude(self, path: Path, pattern: str, is_dir: bool) -> None:
        if is_dir:
            files = self._files_below(path)
            self.excluded[pattern] += files
            self.excluded_dirs[pattern] += 1
            self.not_filed.append(NotFiledEntry.folder(
                path, NotFiledReason.FOLDER_PATTERN, f"Ordner ausgelassen ({pattern}): {files} Datei(en) darin nicht gelesen"))
            return
        self.excluded[pattern] += 1
        self.not_filed.append(NotFiledEntry.of(NotFiledEntry.place(path), NotFiledReason.FOLDER_PATTERN,
                                               f"ausgelassen ({pattern})", size_bytes=self._size(path)))

    def _file(self, path: Path) -> None:
        file_type = FileTypes.of(path)
        if not file_type.is_wanted:
            left_out = file_type.category == FileCategory.LEFT_OUT
            (self.left_out_types if left_out else self.skipped)[file_type.shown] += 1
            try:
                sha256 = FileHash.sha256(path)
            except OSError:
                sha256 = ""
            self.not_filed.append(NotFiledEntry.of(
                NotFiledEntry.place(path), NotFiledReason.of_code(file_type.reason),
                file_type.refusal(path.name).removeprefix(f"{path.name}: "),
                sha256=sha256, size_bytes=self._size(path)))
            return
        owner = self.owner
        if owner.boilerplate is not None and owner.boilerplate.match(path.name) is not None:
            self.boilerplate.append(str(path))
            self.not_filed.append(NotFiledEntry.of(
                NotFiledEntry.place(path), NotFiledReason.BOILERPLATE,
                f"{BoilerplateNames.LABEL} - mitnehmen mit {BoilerplateNames.FLAG}", size_bytes=self._size(path)))
            return
        self.sources.append(IntakeSource(path, IntakeSource.FILE, local=owner.local, remove_after=False,
                                         presets=owner.presets, provenance=Provenance.file(path),
                                         boilerplate_applies=True))

    def _is_data_dir(self, path: Path) -> bool:
        """fail closed: a folder whose identity cannot be told counts as the data dir (not entered)"""
        if self._data_stat is None:
            return False
        try:
            return os.path.samestat(os.stat(path), self._data_stat)
        except OSError:
            return True

    @staticmethod
    def _link_entry(path: Path) -> NotFiledEntry:
        """a link or junction not followed: one entry (type 'ordner'), its target named as the way in"""
        try:
            target = f" (Ziel {os.readlink(path)})"
        except (OSError, ValueError):
            target = ""
        return NotFiledEntry.folder(path, NotFiledReason.FOLDER_PATTERN,
                                    f"Verknüpfung nicht verfolgt{target} - das Ziel selbst angeben: "
                                    "'papierkram dokumente intake <Ziel>'")

    @staticmethod
    def _is_junction(entry: os.DirEntry) -> bool:
        try:
            return entry.is_junction()
        except (AttributeError, OSError):
            return False

    def _relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    @staticmethod
    def _ranked(counts: Counter) -> list[tuple[str, int]]:
        """most first, ties by name"""
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))

    def _excluded_text(self, pattern: str, files: int) -> str:
        folders = self.excluded_dirs[pattern]
        return f"{pattern}: " + (f"{folders} Ordner, " if folders else "") + f"{files} Datei(en)"

    def note(self) -> str:
        parts = [f"{len(self.sources)} Dokument(e)"]
        for counts, what in ((self.left_out_types, "bewusst ausgelassen (keine Unterlage)"),
                             (self.skipped, "nicht unterstützt (wie sie hineinkommen: 'papierkram dokumente nicht-aufgenommen')")):
            if counts:
                shown = ", ".join(f"{ext} {n}" for ext, n in self._ranked(counts)[:self.SHOWN_TYPES])
                more = len(counts) - self.SHOWN_TYPES
                parts.append(f"{sum(counts.values())} Datei(en) {what}: {shown}"
                             + (f", {more} weitere Typen" if more > 0 else ""))
        if self.excluded:
            parts.append(f"{sum(self.excluded.values())} Datei(en) ausgelassen ("
                         + ", ".join(self._excluded_text(p, n) for p, n in self._ranked(self.excluded)) + ")")
        if self.links:
            parts.append(f"{self.links} Verknüpfung(en) nicht verfolgt")
        if self.data_dir_skipped:
            parts.append("der Datenordner wird nie gelesen")
        if self.unreadable:
            parts.append(f"nicht lesbar: {', '.join(self.unreadable)}")
        return f"Ordner {self.root}: " + "; ".join(parts)
