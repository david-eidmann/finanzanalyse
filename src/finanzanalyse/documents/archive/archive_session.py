"""What every 'finanz dokumente' command starts with: the index refreshed from the sidecars, then
the store, the repository and the tag catalogue at hand."""
from __future__ import annotations

import datetime as dt

from ...contracts.akte_layout import AkteLayout
from ..akten_index import AktenIndex
from ..documents_error import DocumentsError
from .archive_index import ArchiveIndex
from .archive_repository import ArchiveRepository
from .document_store import DocumentStore
from .index_report import IndexReport
from .tag_catalog import TagCatalog


class ArchiveSession:
    def __init__(self, ctx, quiet: bool = False):
        self.ctx = ctx
        self.index = ArchiveIndex(ctx)
        self.report: IndexReport = self.index.refresh(quiet=quiet)
        self._catalog: TagCatalog | None = None

    @property
    def store(self) -> DocumentStore:
        return self.index.store

    @property
    def repo(self) -> ArchiveRepository:
        return ArchiveRepository(self.ctx.database)

    @property
    def catalog(self) -> TagCatalog:
        if self._catalog is None:
            self._catalog = TagCatalog.load(self.ctx)
        return self._catalog

    def refresh(self) -> IndexReport:
        """after a write: pick up the changed sidecars (quietly)"""
        self.report = self.index.refresh(quiet=True)
        return self.report

    @staticmethod
    def akte_key(text: str) -> str:
        """'versicherung/beispiel_kfz' checked by AkteLayout (DocumentsError with the reason)"""
        try:
            return AkteLayout.check_key(text)
        except ValueError as e:
            raise DocumentsError(str(e)) from None

    @staticmethod
    def parse_day(text: str | None) -> dt.date:
        """--stichtag JJJJ-MM-TT, default today"""
        return AktenIndex.parse_day(text)
