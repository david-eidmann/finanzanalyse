"""The filing state of a planned document, filled by the filing step (agent FILE), not by the grouping:
which archive document it became. current=False: the document was changed after filing (the next run
replaces the archived document)."""
from __future__ import annotations

from dataclasses import dataclass

from ..scan_error import ScanError


@dataclass(frozen=True)
class FilingState:
    sha256: str                     # archive document (sha256 of the assembled PDF)
    path: str                       # archive path relative to the data directory
    pages: tuple[str, ...]          # page hashes as filed, in filed order
    area: str = ""                  # chunk label (kuerzel) written into the sidecar; "" = open
    current: bool = True

    KEYS = ("sha256", "pfad", "seiten", "bereich", "aktuell")

    def to_dict(self) -> dict:
        return {"sha256": self.sha256, "pfad": self.path, "seiten": list(self.pages), "bereich": self.area,
                "aktuell": self.current}

    @classmethod
    def from_dict(cls, data: dict) -> "FilingState":
        if not isinstance(data, dict) or set(data) != set(cls.KEYS):
            raise ScanError(f"stapel.json: Ablage-Eintrag hat nicht die Felder {cls.KEYS}: {data!r}")
        return cls(sha256=str(data["sha256"]), path=str(data["pfad"]), pages=tuple(data["seiten"]),
                   area=str(data["bereich"]), current=bool(data["aktuell"]))
