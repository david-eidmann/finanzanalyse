"""The summary numbers of the page accounting ('scan stand', review page). A document Gunnar removed from the
archive is not among 'documents'; its pages count as 'removed_pages' in the balance."""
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
    removed_documents: int = 0  # documents Gunnar took out of the archive (not among 'documents')
    removed_pages: int = 0      # their pages (status 'entfernt')

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def assigned(self) -> int:
        """the page places with a status, summed over the classes"""
        return (self.document_pages + self.empty + self.privacy + self.separators + self.duplicates + self.unclear
                + self.removed_pages)

    @property
    def balanced(self) -> bool:
        """every page place has exactly one status"""
        return self.pages == self.assigned

    def terms(self) -> str:
        """'a in Dokumenten + b leer + ...' - the one wording of the balance ('scan lauf', 'scan stand', review page)"""
        text = (f"{self.document_pages} in Dokumenten + {self.empty} leer + {self.privacy} Sichtschutz + "
                f"{self.separators} Trenner + {self.duplicates} Dubletten + {self.unclear} unklar")
        if self.removed_pages:
            text += f" + {self.removed_pages} von Gunnar entfernt"
        return text
