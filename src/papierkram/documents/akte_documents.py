"""The archived documents of one Akte (those whose sidecar lists it) as the Akten code needs them:
count, tags, open deadlines, and the resolution of a 'quelle' from akte.toml.

A quelle names a document of this Akte by its stored file name ('2026-11-14_..._a3f9c2e1.pdf') or by
its original name as delivered ('Beitragsrechnung_2026.pdf' - what akte.toml lines written before the
archive say), case-insensitive. Read ArchiveIndex.refresh() first.

Each paper counts once: documents (count, tags, deadlines) are the papers of the Akte - a paper
belongs to it when any of its files does (a link is a pointer only, every file keeps its own Akten),
shown through its main document; a quelle may still name a version's file (resolve looks at every
file of the Akte)."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ..db.database import Database
from .archive.archive_repository import ArchiveRepository
from .archive.archived_document import ArchivedDocument
from .archive.deadline_entry import DeadlineEntry
from .archive.deadline_list import DeadlineList


class AkteDocuments:
    def __init__(self, akte_key: str, files: Iterable[ArchivedDocument],
                 papers: Iterable[ArchivedDocument] | None = None):
        """files: the files listing this Akte (versions included); papers: the papers of the Akte
        (default: the files that are no version)"""
        self.akte_key = akte_key
        self.files = tuple(files)
        self.documents = tuple(papers) if papers is not None else tuple(d for d in self.files if not d.is_version)

    @classmethod
    def by_akte(cls, db: Database) -> dict[str, "AkteDocuments"]:
        repo = ArchiveRepository(db)
        files, papers = repo.by_akte(with_versions=True), repo.by_akte()
        return {key: cls(key, files.get(key, ()), papers.get(key, ())) for key in files.keys() | papers.keys()}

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
            for d in self.files:
                if name_of(d).casefold() == wanted:
                    return d
        return None

    def tagged(self, *keys: str) -> list[ArchivedDocument]:
        """documents carrying at least one of these tag keys"""
        return [d for d in self.documents if any(k in d.paper_tag_keys for k in keys)]

    def open_deadlines(self, today: dt.date) -> list[DeadlineEntry]:
        """open 'frist' entries (no tag erledigt), earliest first; overdue ones are marked"""
        return [e for e in DeadlineList.of(self.documents, today) if e.kind == "frist"]
