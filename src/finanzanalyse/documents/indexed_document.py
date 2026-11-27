"""A row of the document index (table document)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class IndexedDocument:
    path: str
    sha256: str
    akte_key: str | None
    date: dt.date | None
    kind: str
    title: str
    size: int

    @property
    def file_name(self) -> str:
        return self.path.rsplit("/", 1)[-1]
