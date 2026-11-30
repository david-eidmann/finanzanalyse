"""Something in akten/ that does not follow docs/akten.md, found by the scan or the sync (the
Akten side of the archive index included: documents naming an unknown Akte, links into the void)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SyncProblem:
    KIND_LABELS = {
        "ohne_akte_toml": "Akte ohne akte.toml",
        "fehl_abgelegt": "liegt nicht an seinem Platz",
        "ordner": "unbekannter Ordner",
        "verweis": "akte.toml verweist auf ein Dokument, das die Akte im Archiv nicht hat",
        "akte": "Dokument im Archiv nennt eine Akte, die es nicht gibt",
        "verknuepfung": "Verknüpfung zeigt ins Leere",
    }

    kind: str
    path: str      # 'akten/...', an akte key or an archive path 'dokumente/...'
    text: str

    def __post_init__(self):
        if self.kind not in self.KIND_LABELS:
            raise ValueError(f"problem kind {self.kind!r}")

    def line(self) -> str:
        return f"{self.path}: {self.text}"
