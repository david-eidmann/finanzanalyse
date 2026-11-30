"""One document found by ArchiveSearch, with a snippet of the matching text. found_in: the id of the
version whose text matched, when the hit is shown through its main document ("" = the document itself).
snippet_parts: the full-text snippet as (text, highlighted) pieces without markup (() when the snippet
is no full-text excerpt)."""
from __future__ import annotations

from dataclasses import dataclass

from .archived_document import ArchivedDocument


@dataclass(frozen=True)
class ArchiveSearchHit:
    document: ArchivedDocument
    snippet: str
    found_in: str = ""
    snippet_parts: tuple[tuple[str, bool], ...] = ()

    def to_dict(self) -> dict:
        return {**self.document.to_dict(), "ausschnitt": self.snippet, "gefunden_in_fassung": self.found_in or None}
