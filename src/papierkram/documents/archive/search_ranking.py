"""What ArchiveSearch.rank found, before any document is loaded: the step information (an
ArchiveSearchResult without hits), the papers in rank order as (id, found_in) - found_in names the
version whose text matched ("" = the paper itself) - and the full-text expression of the winning step
(None: the step listed by tags only, no excerpt). ArchiveSearch.hits turns any slice of ranked into
hits; only that slice's documents and excerpts are read."""
from __future__ import annotations

from dataclasses import dataclass, field

from .archive_search_result import ArchiveSearchResult


@dataclass
class SearchRanking:
    result: ArchiveSearchResult
    ranked: list[tuple[str, str]] = field(default_factory=list)
    expression: str | None = None
