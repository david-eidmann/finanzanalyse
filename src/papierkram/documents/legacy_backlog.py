"""The files of the former document folders of akten/ (dokumente/ of an Akte, _unsortiert/) that the
archive does not hold yet - between migration 0200 and 'papierkram dokumente uebernehmen'. While there
are any, the Akten views count too few documents; every command that refreshes the Akten index
says so (warning), 'akten list' marks the Akte and the Fehlliste names the takeover instead of
reporting missing documents that only wait in the old folder."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .archive.archive_repository import ArchiveRepository
from .legacy_folder import LegacyFolder
from .scanned_file import ScannedFile


@dataclass(frozen=True)
class LegacyBacklog:
    COMMAND = "papierkram dokumente uebernehmen"

    folders: tuple[LegacyFolder, ...] = ()

    @classmethod
    def of(cls, files: Iterable[ScannedFile], repo: ArchiveRepository) -> "LegacyBacklog":
        """files: the legacy files of an AkteTreeScanner scan"""
        grouped: dict[str, list[ScannedFile]] = {}
        for f in files:
            grouped.setdefault(f.folder, []).append(f)
        folders = []
        for folder, group in sorted(grouped.items()):
            archived = sum(1 for f in group if repo.find_sha(f.sha256) is not None)
            folders.append(LegacyFolder(folder, group[0].akte_key, archived, len(group) - archived))
        return cls(tuple(folders))

    @property
    def pending(self) -> int:
        return sum(f.pending for f in self.folders)

    def pending_of(self, akte_key: str) -> int:
        return sum(f.pending for f in self.folders if f.akte_key == akte_key)

    def warning(self) -> str | None:
        if not self.pending:
            return None
        return (f"{self.pending} Datei(en) in alten Dokumentordnern unter akten/ noch nicht ins Archiv "
                f"übernommen - die Akten zeigen sie noch nicht; '{self.COMMAND}'")
