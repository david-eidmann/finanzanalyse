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
    bank_files_uploaded: int = 0
    warnings: list[str] = field(default_factory=list)  # the target is done, but Gunnar should look

    def describe(self) -> str:
        """one German line for Gunnar"""
        if self.error:
            return f"{self.target}: FEHLER {self.error}"
        extra = f", {self.bank_files_uploaded} neue Bankdatei(en)" if self.target == "Cloud" else ""
        return (f"{self.target}: {self.files_written} Datei(en) geschrieben, "
                f"{self.files_removed} alte entfernt{extra} ({self.folder})")
