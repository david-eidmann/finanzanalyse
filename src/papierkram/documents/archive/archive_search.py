"""'papierkram dokumente suche': tags plus full text, widened step by step until something is found
(design section 5). The first step with hits wins and is named in the output:

1. tags (incl. umfasst) AND all words of the text;
2. tags (still the given filter) AND any word, as prefix;
3. tags widened by 'verwandt' AND any word (prefix);
4. no tag filter: every given tag as a word in the text (typed spelling or catalogue name) AND all
   words of the text (no text: the tag words alone), everything as prefix.

Steps that do not apply (no text, no tags) are skipped.

Each paper is found once: a full-text hit in a valid version counts as a hit of its main document
(ArchiveSearchHit.found_in names the version), and a tag filter applies to the whole paper (a tag of
any of its files counts - ArchiveRepository.with_tags). with_versions=True ('suche --mit-fassungen')
lists and filters every file on its own.

rank() and hits() are the two halves of search() for a paged list (PaperQuery): rank() decides the
step and the order on ids only (with an 'among' restriction from the other filters, applied in every
step), hits() reads documents and excerpts for one page."""
from __future__ import annotations

from ..documents_error import DocumentsError
from .archive_repository import ArchiveRepository
from .archive_search_hit import ArchiveSearchHit
from .archive_search_result import ArchiveSearchResult
from .archived_document import ArchivedDocument
from .fts_expression import FtsExpression
from .paper_filter import PaperFilter
from .search_ranking import SearchRanking
from .search_snippet import SearchSnippet
from .snippet_budget import SnippetBudget
from .tag_catalog import TagCatalog
from .tag_filter import TagFilter


class ArchiveSearch:
    SUMMARY_SNIPPET = 160

    def __init__(self, repo: ArchiveRepository, catalog: TagCatalog, with_versions: bool = False):
        self.repo = repo
        self.catalog = catalog
        self.with_versions = with_versions

    def search(self, text: str, tags: list[str] | tuple[str, ...] = ()) -> ArchiveSearchResult:
        ranking = self.rank(text, tags)
        ranking.result.hits = self.hits(ranking.ranked, ranking.expression)
        return ranking.result

    def rank(self, text: str, tags: list[str] | tuple[str, ...] = (), among: set[str] | None = None) -> SearchRanking:
        """the steps (see above) on ids only: the step that found something and its papers in rank
        order; among: only these ids count as found, in every step (the other filters of a paged list).
        No document and no excerpt is read here - hits() does that for the slice shown."""
        text = (text or "").strip()
        tag_filter = TagFilter(self.catalog, list(tags))
        has_text = bool(FtsExpression.words(text))
        if not has_text and not tag_filter:
            raise DocumentsError("Gunnar, bitte Suchwörter oder --tag angeben")
        ranking = SearchRanking(ArchiveSearchResult(step=None, filter_notes=tag_filter.notes()))
        groups = lambda: tag_filter.groups() if tag_filter else None
        # (number, expression, tag groups) - built only when the step is reached, as each may refuse its input
        steps = [(1, lambda: FtsExpression.all_of(text) if has_text else None, groups)]
        if has_text:
            steps.append((2, lambda: FtsExpression.any_of(text), groups))
        if tag_filter:
            steps.append((3, lambda: FtsExpression.any_of(text) if has_text else None, tag_filter.widened))
            steps.append((4, lambda: self._tag_words_expression(text, tag_filter), lambda: None))
        for number, expression_of, groups_of in steps:
            ranking.result.tried.append(number)
            expression = expression_of()
            ranked = self._step(expression, groups_of(), among)
            if ranked:
                ranking.result.step, ranking.ranked, ranking.expression = number, ranked, expression
                break
        return ranking

    def hits(self, ranked: list[tuple[str, str]], expression: str | None,
             budget: SnippetBudget | None = None) -> list[ArchiveSearchHit]:
        """hits for these (id, found_in) in this order: their documents and, with an expression, the
        excerpts of the matching files (else the summary) - nothing else is read; budget: the time for
        the excerpts (ArchiveRepository.fts_snippets)"""
        found = {d.sha256: d for d in self.repo.by_shas([sha for sha, _ in ranked])}
        if expression is None:
            return [ArchiveSearchHit(found[sha], self._summary(found[sha])) for sha, _ in ranked if sha in found]
        snippets = self.repo.fts_snippets(expression, [found_in or sha for sha, found_in in ranked if sha in found],
                                          budget)
        result = []
        for sha, found_in in ranked:
            if sha in found:
                snippet = snippets.get(found_in or sha, SearchSnippet(""))
                result.append(ArchiveSearchHit(found[sha], snippet.text, found_in, snippet.parts))
        return result

    @staticmethod
    def _tag_words_expression(text: str, tag_filter: TagFilter) -> str:
        """step 4: every given tag as a word in the text (one of its spellings) AND all text words,
        everything as prefix"""
        parts = [f"({FtsExpression.any_phrase(spellings)})" for spellings in tag_filter.spellings()]
        if FtsExpression.words(text):
            parts.append(f"({FtsExpression.all_of(text, prefix=True)})")
        return " AND ".join(parts)

    def _step(self, expression: str | None, groups: list[frozenset[str]] | None,
              among: set[str] | None) -> list[tuple[str, str]]:
        """(id, found_in) of one step, ranked: by tags only newest first, else by full-text rank"""
        allowed = None
        if groups is not None:
            ids = self.repo.paper_ids(PaperFilter(tag_groups=tuple(groups)), "date_desc",
                                      with_versions=self.with_versions)
            if expression is None:
                return [(sha, "") for sha in ids if among is None or sha in among]
            allowed = set(ids)
            if not allowed:
                return []
        matches = [(sha, "") for sha in self.repo.fts_ids(expression)]
        if not self.with_versions:
            matches = self._onto_mains(matches)
        return [m for m in matches if (allowed is None or m[0] in allowed) and (among is None or m[0] in among)]

    def _onto_mains(self, matches: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """a hit in a valid version becomes a hit of its main (best rank wins, once per paper)"""
        mains = self.repo.mains()
        result, seen = [], set()
        for sha, _ in matches:
            main = mains.get(sha, "")
            paper = main or sha
            if paper not in seen:
                seen.add(paper)
                result.append((paper, sha if main else ""))
        return result

    def _summary(self, d: ArchivedDocument) -> str:
        text = d.summary or d.title
        return text if len(text) <= self.SUMMARY_SNIPPET else text[:self.SUMMARY_SNIPPET - 1] + "…"
