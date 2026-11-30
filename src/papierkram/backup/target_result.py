"""Outcome of one backup target (local folder or cloud folder)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TargetResult:
    target: str                 # 'lokal' or 'Cloud'
    folder: str
    error: str | None = None
    files_written: int = 0
    files_removed: int = 0
    # mirrored tree name ('bank', 'dokumente') -> files uploaded by this run; only trees that ran
    uploaded: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)  # the target is done, but Gunnar should look
    documents_purged: int = 0   # documents on the removal record deleted from this copy (RemovedDocuments)

    def describe(self) -> str:
        """one German line for Gunnar"""
        if self.error:
            return f"{self.target}: FEHLER {self.error}"
        extra = "".join(f", {n} neue Datei(en) in {tree}" for tree, n in self.uploaded.items())
        if self.documents_purged:
            extra += f", {self.documents_purged} entfernte Dokumente aus der Sicherung gelöscht"
        return (f"{self.target}: {self.files_written} Datei(en) geschrieben, "
                f"{self.files_removed} alte entfernt{extra} ({self.folder})")
