"""One page of a paper list (PaperQuery.run): how many papers the whole list has, which slice this is,
the order applied, the hits of the slice (ArchiveSearchHit: the paper's main document, the excerpt and
the version whose text matched), the search step information when a text was searched (an
ArchiveSearchResult without hits: step, steps tried, tag notes) and the tag notes ('arbeit (mit
gärtnerei)') of the tags given."""
from __future__ import annotations

from dataclasses import dataclass, field

from .archive_search_hit import ArchiveSearchHit
from .archive_search_result import ArchiveSearchResult


@dataclass(frozen=True)
class PaperPage:
    total: int
    offset: int
    limit: int
    sort: str
    hits: list[ArchiveSearchHit] = field(default_factory=list)
    search: ArchiveSearchResult | None = None
    filter_notes: list[str] = field(default_factory=list)

    @property
    def pages(self) -> int:
        """number of pages of this size (at least 1)"""
        return max(1, -(-self.total // self.limit))
