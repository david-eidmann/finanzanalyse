"""The one entry for 'papers with filters, paged' (the local web page): every paper once (versions
collapsed onto their main document), filtered, sorted, one page loaded.

- text: searched with ArchiveSearch's steps (tags given as in 'dokumente suche'); the other filters
  (PaperFilter, state) restrict every step ('among'). Order 'relevance' (default with text) is the
  search's rank; the date orders re-sort the hits. Excerpts are read for the page only.
- no text: the tags given are a filter (TagFilter.groups(): AND, each with what it umfasst), the
  list is ordered by ArchiveRepository.paper_ids (default newest paper date first); 'relevance' falls
  back to that default. snippet_budget: the time for the page's excerpts (SnippetBudget; None = no limit).
- state ('offen', 'ueberfaellig', 'erledigt'): decided by DeadlineList through PaperDeadline - SQL only
  narrows to the papers with any frist, faellig or handlungsbedarf (ArchiveRepository.dated_papers),
  those are loaded and judged.
Only the page's documents are loaded (ArchiveRepository.by_shas); ids are all that is held of the rest."""
from __future__ import annotations

import datetime as dt

from ..documents_error import DocumentsError
from .archive_repository import ArchiveRepository
from .archive_search import ArchiveSearch
from .archive_search_hit import ArchiveSearchHit
from .fts_expression import FtsExpression
from .paper_deadline import PaperDeadline
from .paper_filter import PaperFilter
from .paper_page import PaperPage
from .snippet_budget import SnippetBudget
from .tag_catalog import TagCatalog
from .tag_filter import TagFilter


class PaperQuery:
    RELEVANCE = "relevance"
    SORTS = (RELEVANCE, *ArchiveRepository.ORDERS)
    DEFAULT_ORDER = "date_desc"

    def __init__(self, repo: ArchiveRepository, catalog: TagCatalog):
        self.repo = repo
        self.catalog = catalog

    def run(self, text: str = "", tags: list[str] | tuple[str, ...] = (), paper_filter: PaperFilter | None = None,
            state: str | None = None, sort: str | None = None, offset: int = 0, limit: int = 25,
            today: dt.date | None = None, snippet_budget: SnippetBudget | None = None) -> PaperPage:
        text = (text or "").strip()
        paper_filter = paper_filter or PaperFilter()
        has_text = bool(FtsExpression.words(text))
        if offset < 0 or limit < 1:
            raise DocumentsError(f"Seite ab {offset} mit {limit} Einträgen gibt es nicht")
        if sort is not None and sort not in self.SORTS:
            raise DocumentsError(f"Sortierung {sort!r} unbekannt (erlaubt: {', '.join(self.SORTS)})")
        if state:
            PaperDeadline.check(state)
        sort = sort or (self.RELEVANCE if has_text else self.DEFAULT_ORDER)
        if sort == self.RELEVANCE and not has_text:
            sort = self.DEFAULT_ORDER
        today = today or dt.date.today()
        if has_text:
            return self._searched(text, list(tags), paper_filter, state, sort, offset, limit, today, snippet_budget)
        tag_filter = TagFilter(self.catalog, list(tags))
        listed = paper_filter.with_tag_groups(tag_filter.groups()) if tag_filter else paper_filter
        ids = self.repo.paper_ids(listed, sort)
        if state:
            allowed = self._in_state(listed, state, today)
            ids = [sha for sha in ids if sha in allowed]
        hits = [ArchiveSearchHit(d, "") for d in self.repo.by_shas(ids[offset:offset + limit])]
        return PaperPage(len(ids), offset, limit, sort, hits, None, tag_filter.notes())

    def _searched(self, text: str, tags: list[str], paper_filter: PaperFilter, state: str | None, sort: str,
                  offset: int, limit: int, today: dt.date, budget: SnippetBudget | None) -> PaperPage:
        if state:
            among = self._in_state(paper_filter, state, today)
        elif paper_filter:
            among = set(self.repo.paper_ids(paper_filter))
        else:
            among = None
        search = ArchiveSearch(self.repo, self.catalog)
        ranking = search.rank(text, tags, among)
        ranked = ranking.ranked
        if sort != self.RELEVANCE:
            position = {sha: i for i, sha in enumerate(self.repo.paper_ids(paper_filter, sort))}
            ranked = sorted((r for r in ranked if r[0] in position), key=lambda r: position[r[0]])
        hits = search.hits(ranked[offset:offset + limit], ranking.expression, budget)
        return PaperPage(len(ranked), offset, limit, sort, hits, ranking.result, ranking.result.filter_notes)

    def _in_state(self, paper_filter: PaperFilter, state: str, today: dt.date) -> set[str]:
        """ids of the papers passing paper_filter whose deadline state matches (PaperDeadline)"""
        return {d.sha256 for d in self.repo.dated_papers(paper_filter)
                if PaperDeadline.of(d, today).matches(state)}
