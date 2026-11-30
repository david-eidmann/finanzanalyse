"""What the matcher says about two files: LINK (certainly the same paper - listed as certain, linked
only by hand) or POSSIBLE ("mögliche Dublette" - listed for Gunnar), with the reason in German and the
measured similarities (None when the text fingerprint alone decided). The matcher never links:
ordered() names which file would be the main document by the documents module's own rule (MainChoice;
a file that already is a main stays main), so commands() are the exact commands Gunnar types."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.archived_document import ArchivedDocument
from .main_choice import MainChoice


@dataclass(frozen=True)
class PairVerdict:
    LINK, POSSIBLE = "verknuepfen", "moeglich"
    LINK_COMMAND = "papierkram dokumente dubletten verknuepfen"
    SEPARATE_COMMAND = "papierkram dokumente dubletten trennen"

    first: ArchivedDocument
    second: ArchivedDocument
    kind: str
    reason: str
    words: float | None = None
    numbers: float | None = None

    @property
    def shas(self) -> tuple[str, str]:
        return self.first.sha256, self.second.sha256

    def ordered(self) -> tuple[ArchivedDocument, ArchivedDocument]:
        """(main, version) as 'verknuepfen' would be called for this pair"""
        mains = [d for d in (self.first, self.second) if d.version_count]
        main = MainChoice.of((self.first, self.second), mains[0] if len(mains) == 1 else None)
        return (self.first, self.second) if main is self.first else (self.second, self.first)

    def commands(self) -> dict[str, str]:
        main, version = self.ordered()
        ids = f"{main.sha256[:8]} {version.sha256[:8]}"
        return {"verknuepfen": f"{self.LINK_COMMAND} {ids}", "trennen": f"{self.SEPARATE_COMMAND} {ids}"}

    def line(self) -> str:
        return f"{self.first.line()}\n      = {self.second.line()}\n      ({self.reason})"

    def to_dict(self) -> dict:
        rounded = lambda v: None if v is None else round(v, 3)
        return {"art": self.kind, "dokumente": [self.first.sha256, self.second.sha256],
                "dateien": [self.first.file_name, self.second.file_name], "grund": self.reason,
                "text_aehnlichkeit": rounded(self.words), "zahlen_aehnlichkeit": rounded(self.numbers),
                "befehle": self.commands()}
