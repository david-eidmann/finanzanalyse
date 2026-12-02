"""What every 'papierkram dokumente' command starts with: the index refreshed from the sidecars, then
the store, the repository and the tag catalogue at hand."""
from __future__ import annotations

import datetime as dt

from ...contracts.akte_layout import AkteLayout
from ..akten_index import AktenIndex
from ..documents_error import DocumentsError
from .archive_index import ArchiveIndex
from .archive_repository import ArchiveRepository
from .archived_document import ArchivedDocument
from .document_store import DocumentStore
from .hidden_document_lookup import HiddenDocumentLookup
from .index_report import IndexReport
from .stored_document import StoredDocument
from .tag_key import TagKey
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

    @property
    def classification(self):
        """the classification rules regeln/einstufung.toml (ClassificationRules), read once per session"""
        if getattr(self, "_classification", None) is None:
            from ..classification.classification_rules import ClassificationRules   # no import cycle at load
            self._classification = ClassificationRules.load(self.ctx)
        return self._classification

    def refresh(self) -> IndexReport:
        """after a write of many sidecars: pick them up (the start already named the problems)"""
        self.report = self.index.refresh(quiet=True, announce=False)
        return self.report

    def index_document(self, doc: StoredDocument) -> IndexReport:
        """after the store wrote one document (add, rewrite): index just that one"""
        report = self.index.index_document(doc)
        if report.problems:
            raise DocumentsError("; ".join(p.line() for p in report.problems))
        return report

    def document(self, ref: str) -> ArchivedDocument:
        """ArchiveRepository.get, but a ref that means a document missing from the index because
        its sidecar cannot be read names that file and the reason"""
        repo = self.repo
        if not repo.find(ref):
            hidden = HiddenDocumentLookup(self.store, self.report.problems).matching(ref)
            if hidden is not None:
                raise DocumentsError(f"{ref.strip()!r} ist {hidden.path}, steht aber nicht im Index - "
                                     f"{hidden.text}. Bitte das reparieren ('papierkram dokumente reindex' "
                                     "zeigt alle Fälle).")
        return repo.get(ref)

    def other_files_note(self, doc: ArchivedDocument, kind: str, values: list[str]) -> list[str]:
        """kind 'tag' or 'akte': for each value doc lacks, the other files of its paper (main or
        versions) that carry it - each file keeps its own tags and Akten (a link is a pointer only)"""
        main = self.repo.find_sha(doc.main_sha) if doc.is_version else doc
        others = [m for m in (main.members if main is not None else ()) if m.sha256 != doc.sha256]
        lines = []
        for value in values:
            for m in others:
                if (TagKey.of(value) in m.tag_keys) if kind == "tag" else (value in m.akten):
                    remove = (f"tag remove {m.sha256[:8]} {value}" if kind == "tag"
                              else f"akte {m.sha256[:8]} {value} --entfernen")
                    lines.append(f"Gunnar, {value} steht auf {m.sha256[:8]} {m.file_name} (dasselbe Papier) - "
                                 f"dort entfernen: 'papierkram dokumente {remove}'.")
        return lines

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
