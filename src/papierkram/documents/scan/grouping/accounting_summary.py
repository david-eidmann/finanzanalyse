"""The summary numbers of the page accounting ('scan stand', review page)."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class AccountingSummary:
    feeds: int
    pages: int
    documents: int
    document_pages: int
    empty: int
    privacy: int
    separators: int
    duplicates: int
    missing_pages: int          # sum of the missing page numbers over all documents
    unclear: int
    open_documents: int         # documents without a separator yet (chunk open)
    problems: int               # invariant violations (each page is then 'unklar')

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def balanced(self) -> bool:
        """every page place has exactly one status"""
        return self.pages == (self.document_pages + self.empty + self.privacy + self.separators
                              + self.duplicates + self.unclear)
