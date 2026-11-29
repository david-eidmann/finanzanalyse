"""One document found by ArchiveSearch, with a snippet of the matching text."""
from __future__ import annotations

from dataclasses import dataclass

from .archived_document import ArchivedDocument


@dataclass(frozen=True)
class ArchiveSearchHit:
    document: ArchivedDocument
    snippet: str

    def to_dict(self) -> dict:
        return {**self.document.to_dict(), "ausschnitt": self.snippet}
