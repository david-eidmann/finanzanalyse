"""What DocumentReader learned locally about one file: its text layer (None: none or not
readable), its page count (None: unknown or not paged - a .txt, a file read by a local reader) and
whether the local text reader failed on a PDF that may still go to the API (then text is None and
nothing about the content was checked locally - the bank content check is impossible).

extracted: for a file of an EXTRACTED type (DocumentMediaType) what its local reader returned - text
equals extracted.text; the notes and table heads travel with it (header-only call, bank rule)."""
from __future__ import annotations

from dataclasses import dataclass

from ..localtext.extracted_text import ExtractedText


@dataclass(frozen=True)
class LocalReading:
    text: str | None
    pages: int | None
    locally_unreadable: bool = False
    extracted: ExtractedText | None = None
