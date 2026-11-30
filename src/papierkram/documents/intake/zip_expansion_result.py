"""The run's sources after ZipExpansion: every ZIP archive replaced by its member sources (at the
archive's position, in archive order), the entries of the list 'nicht aufgenommen' for everything of
the archives that did not become a source, and per archive what became of it (ZipContainer, for
releasing the archive after the run)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..notfiled.not_filed_entry import NotFiledEntry
from .intake_source import IntakeSource
from .zip_container import ZipContainer


@dataclass
class ZipExpansionResult:
    sources: list[IntakeSource] = field(default_factory=list)
    containers: list[ZipContainer] = field(default_factory=list)

    @property
    def not_filed(self) -> list[NotFiledEntry]:
        return [entry for container in self.containers for entry in container.entries]
