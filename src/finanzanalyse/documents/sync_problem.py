"""Something in akten/ that does not follow docs/akten.md, found by the scan or the sync."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SyncProblem:
    KIND_LABELS = {
        "name": "Dateiname verletzt das Schema",
        "doppelt": "gleicher Inhalt (SHA-256) mehrfach",
        "ohne_akte_toml": "Akte ohne akte.toml",
        "fehl_abgelegt": "liegt nicht an seinem Platz",
        "ordner": "unbekannter Ordner",
        "verweis": "akte.toml verweist auf eine fehlende Datei",
        "verknuepfung": "Verknüpfung zeigt ins Leere",
    }

    kind: str
    path: str      # 'akten/...' or an akte key
    text: str

    def __post_init__(self):
        if self.kind not in self.KIND_LABELS:
            raise ValueError(f"problem kind {self.kind!r}")

    def line(self) -> str:
        return f"{self.path}: {self.text}"
