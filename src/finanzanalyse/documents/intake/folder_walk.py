"""One walk of a folder tree for FolderSources (see there): the document files as IntakeSources and
the counts of what was not read, for the note of this folder argument. Listing and stat() only.

Nothing is left out silently: an excluded entry counts per pattern with its folders and the files
below them (one '*_files' folder of 151 files is "1 Ordner, 151 Dateien"); names the store ignores
(dot folders like '.venv' that no pattern names, desktop.ini, Thumbs.db, temp_*) are counted the
same way as "ignoriert". The exclusion patterns are checked first, so '.venv' counts under its own
pattern of [ordner] ausschluss. A document file whose name is boilerplate (owner.boilerplate, None
with --mit-beipack) is listed in `boilerplate`, not taken; the intake report shows it as a group."""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from ..archive.document_store import DocumentStore
from ..archive.provenance import Provenance
from ..transcription.document_media_type import DocumentMediaType
from .intake_source import IntakeSource


class FolderWalk:
    NO_EXTENSION = "(ohne Endung)"
    IGNORED = "ignoriert (versteckt, temp_*, desktop.ini)"
    SHOWN_TYPES = 8

    def __init__(self, owner, root: Path):
        self.owner = owner
        self.root = root
        self.sources: list[IntakeSource] = []
        self.boilerplate: list[str] = []                 # document files left out as Beipack (BoilerplateNames)
        self.skipped: Counter[str] = Counter()
        self.excluded: Counter[str] = Counter()          # pattern -> files below / excluded files
        self.excluded_dirs: Counter[str] = Counter()     # pattern -> excluded folders
        self.links = 0
        self.unreadable: list[str] = []
        self.data_dir_skipped = False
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
                self.unreadable.append(f"{self._relative(Path(folder))} ({e.strerror or type(e).__name__})")
                continue
            subfolders = []
            for entry in entries:
                path = Path(entry.path)
                if entry.is_symlink() or self._is_junction(entry):
                    self.links += 1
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
                    self.excluded[pattern] += self._files_below(path) if is_dir else 1
                    self.excluded_dirs[pattern] += 1 if is_dir else 0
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
    def _files_below(folder: Path) -> int:
        """the files below a folder left out (listing only, links not followed, unreadable parts skipped)"""
        return sum(len(files) for _, _, files in os.walk(folder, followlinks=False))

    def _file(self, path: Path) -> None:
        if path.suffix.lower() not in DocumentMediaType.BY_EXTENSION:
            self.skipped[path.suffix.lower() or self.NO_EXTENSION] += 1
            return
        owner = self.owner
        if owner.boilerplate is not None and owner.boilerplate.match(path.name) is not None:
            self.boilerplate.append(str(path))
            return
        self.sources.append(IntakeSource(path, IntakeSource.FILE, local=owner.local, remove_after=False,
                                         presets=owner.presets, provenance=Provenance.file(path)))

    def _is_data_dir(self, path: Path) -> bool:
        """fail closed: a folder whose identity cannot be told counts as the data dir (not entered)"""
        if self._data_stat is None:
            return False
        try:
            return os.path.samestat(os.stat(path), self._data_stat)
        except OSError:
            return True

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
        if self.skipped:
            shown = ", ".join(f"{ext} {n}" for ext, n in self._ranked(self.skipped)[:self.SHOWN_TYPES])
            more = len(self.skipped) - self.SHOWN_TYPES
            parts.append(f"{sum(self.skipped.values())} andere Datei(en) nicht gelesen ({shown}"
                         + (f", {more} weitere Typen" if more > 0 else "") + ")")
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
