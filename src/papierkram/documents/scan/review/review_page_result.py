"""What writing the review page gave: where, how big, how long (for the run report and 'scan stand')."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ReviewPageResult:
    path: Path
    size: int               # bytes
    pages: int              # page places shown
    rendered: int           # thumbnails rendered now (the rest from the cache)
    seconds: float
    balanced: bool
    problems: int

    def line(self) -> str:
        mib = self.size / (1 << 20)
        return (f"Prüfseite: {self.path} ({self.pages} Seiten, {mib:.1f} MiB"
                + ("" if self.balanced and not self.problems else ", ACHTUNG: Seitenbilanz geht nicht auf") + ")")

    def lines(self) -> list[str]:
        return [self.line()]

    def to_dict(self) -> dict:
        return {"pfad": str(self.path), "bytes": self.size, "seiten": self.pages, "neu_gerendert": self.rendered,
                "sekunden": round(self.seconds, 2), "bilanz_ok": self.balanced and not self.problems}
