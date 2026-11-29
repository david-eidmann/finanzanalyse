"""What the matcher says about two files: LINK (certainly the same paper - they are linked) or
POSSIBLE ("mögliche Dublette" - only listed for Gunnar), with the reason in German and the measured
similarities (None when the text fingerprint alone decided)."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.archived_document import ArchivedDocument


@dataclass(frozen=True)
class PairVerdict:
    LINK, POSSIBLE = "verknuepfen", "moeglich"

    first: ArchivedDocument
    second: ArchivedDocument
    kind: str
    reason: str
    words: float | None = None
    numbers: float | None = None

    @property
    def shas(self) -> tuple[str, str]:
        return self.first.sha256, self.second.sha256

    def line(self) -> str:
        return f"{self.first.line()}\n      = {self.second.line()}\n      ({self.reason})"

    def to_dict(self) -> dict:
        rounded = lambda v: None if v is None else round(v, 3)
        return {"art": self.kind, "dokumente": [self.first.sha256, self.second.sha256],
                "dateien": [self.first.file_name, self.second.file_name], "grund": self.reason,
                "text_aehnlichkeit": rounded(self.words), "zahlen_aehnlichkeit": rounded(self.numbers)}
