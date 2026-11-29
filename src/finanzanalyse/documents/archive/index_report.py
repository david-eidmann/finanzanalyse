"""What a reindex or refresh of the archive index did and found."""
from __future__ import annotations

from dataclasses import dataclass, field

from .archive_problem import ArchiveProblem


@dataclass
class IndexReport:
    documents: int = 0          # indexed after the run
    read: int = 0               # sidecars (re-)read in this run
    removed: int = 0            # index rows dropped (sidecar gone, changed into a problem)
    links_reattached: int = 0
    problems: list[ArchiveProblem] = field(default_factory=list)

    def summary(self) -> str:
        text = f"{self.documents} Dokument(e) im Index, {self.read} Begleitdatei(en) gelesen"
        if self.removed:
            text += f", {self.removed} entfernt"
        if self.problems:
            text += f", {len(self.problems)} Problem(e)"
        return text

    def by_kind(self) -> dict[str, list[ArchiveProblem]]:
        result: dict[str, list[ArchiveProblem]] = {}
        for p in self.problems:
            result.setdefault(p.kind, []).append(p)
        return {k: result[k] for k in ArchiveProblem.KIND_LABELS if k in result}

    def to_dict(self) -> dict:
        return {"dokumente": self.documents, "gelesen": self.read, "entfernt": self.removed,
                "verknuepfungen_nachgezogen": self.links_reattached,
                "probleme": [p.to_dict() for p in self.problems]}
