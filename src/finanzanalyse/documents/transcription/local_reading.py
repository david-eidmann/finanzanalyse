"""What DocumentReader learned locally about one file: its text layer (None: none or not
readable), its page count (None: unknown or not paged - a .txt) and whether the local text reader
failed on a PDF that may still go to the API (then text is None and nothing about the content was
checked locally - the bank content check is impossible)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LocalReading:
    text: str | None
    pages: int | None
    locally_unreadable: bool = False
