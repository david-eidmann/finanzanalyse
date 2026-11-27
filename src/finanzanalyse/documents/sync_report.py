"""What 'finanz akten sync' did and found."""
from __future__ import annotations

from dataclasses import dataclass, field

from .sync_problem import SyncProblem


@dataclass
class SyncReport:
    akten: int = 0
    akten_with_toml: int = 0
    documents: int = 0
    unsorted: int = 0
    links_reattached: int = 0
    problems: list[SyncProblem] = field(default_factory=list)

    def by_kind(self) -> dict[str, list[SyncProblem]]:
        result: dict[str, list[SyncProblem]] = {}
        for p in self.problems:
            result.setdefault(p.kind, []).append(p)
        return result

    def summary(self) -> str:
        return (f"{self.akten} Akten ({self.akten_with_toml} mit akte.toml), {self.documents} Dokumente "
                f"(davon {self.unsorted} unsortiert), {len(self.problems)} Probleme")
