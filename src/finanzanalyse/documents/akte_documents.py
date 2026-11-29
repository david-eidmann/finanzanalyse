"""The archived documents of one Akte (those whose sidecar lists it) as the Akten code needs them:
count, tags, open deadlines, and the resolution of a 'quelle' from akte.toml.

A quelle names a document of this Akte by its stored file name ('2026-11-14_..._a3f9c2e1.pdf') or by
its original name as delivered ('Beitragsrechnung_2026.pdf' - what akte.toml lines written before the
archive say), case-insensitive. Read ArchiveIndex.refresh() first."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ..db.database import Database
from .archive.archive_repository import ArchiveRepository
from .archive.archived_document import ArchivedDocument
from .archive.deadline_entry import DeadlineEntry
from .archive.deadline_list import DeadlineList


class AkteDocuments:
    def __init__(self, akte_key: str, documents: Iterable[ArchivedDocument]):
        self.akte_key = akte_key
        self.documents = tuple(documents)

    @classmethod
    def by_akte(cls, db: Database) -> dict[str, "AkteDocuments"]:
        return {key: cls(key, docs) for key, docs in ArchiveRepository(db).by_akte().items()}

    @classmethod
    def of(cls, index: dict[str, "AkteDocuments"], akte_key: str) -> "AkteDocuments":
        """the entry of by_akte(), or an empty one for an Akte without documents"""
        return index.get(akte_key) or cls(akte_key, ())

    def __len__(self) -> int:
        return len(self.documents)

    def resolve(self, quelle: str | None) -> ArchivedDocument | None:
        """the document a quelle names: stored file name first, then original name"""
        if not quelle or not quelle.strip():
            return None
        wanted = quelle.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()
        for name_of in (lambda d: d.file_name, lambda d: d.original_name):
            for d in self.documents:
                if name_of(d).casefold() == wanted:
                    return d
        return None

    def tagged(self, *keys: str) -> list[ArchivedDocument]:
        """documents carrying at least one of these tag keys"""
        return [d for d in self.documents if any(d.has_tag(k) for k in keys)]

    def open_deadlines(self, today: dt.date) -> list[DeadlineEntry]:
        """open 'frist' entries (no tag erledigt), earliest first; overdue ones are marked"""
        return [e for e in DeadlineList.of(self.documents, today) if e.kind == "frist"]
