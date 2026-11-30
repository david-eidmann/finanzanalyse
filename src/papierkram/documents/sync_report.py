"""What 'papierkram akten sync' did and found."""
from __future__ import annotations

from dataclasses import dataclass, field

from .legacy_backlog import LegacyBacklog
from .legacy_folder import LegacyFolder
from .sync_problem import SyncProblem


@dataclass
class SyncReport:
    akten: int = 0
    akten_with_toml: int = 0
    documents: int = 0             # documents in the archive index
    documents_in_akten: int = 0    # of these: assigned to at least one Akte
    links_reattached: int = 0
    archive_problems: int = 0      # further problems of the archive store ('papierkram dokumente reindex')
    problems: list[SyncProblem] = field(default_factory=list)
    legacy: list[LegacyFolder] = field(default_factory=list)   # migration hints, not problems

    def by_kind(self) -> dict[str, list[SyncProblem]]:
        result: dict[str, list[SyncProblem]] = {}
        for p in self.problems:
            result.setdefault(p.kind, []).append(p)
        return result

    @property
    def backlog(self) -> LegacyBacklog:
        return LegacyBacklog(tuple(self.legacy))

    def summary(self) -> str:
        return (f"{self.akten} Akten ({self.akten_with_toml} mit akte.toml), {self.documents} Dokument(e) im "
                f"Archiv (davon {self.documents_in_akten} in Akten), {len(self.problems)} Probleme")
