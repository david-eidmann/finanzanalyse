"""'finanz dokumente suche': tags plus full text, widened step by step until something is found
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
lists and filters every file on its own."""
from __future__ import annotations

from ..documents_error import DocumentsError
from .archive_repository import ArchiveRepository
from .archive_search_hit import ArchiveSearchHit
from .archive_search_result import ArchiveSearchResult
from .archived_document import ArchivedDocument
from .fts_expression import FtsExpression
from .tag_catalog import TagCatalog
from .tag_filter import TagFilter


class ArchiveSearch:
    SUMMARY_SNIPPET = 160

    def __init__(self, repo: ArchiveRepository, catalog: TagCatalog, with_versions: bool = False):
        self.repo = repo
        self.catalog = catalog
        self.with_versions = with_versions

    def search(self, text: str, tags: list[str] | tuple[str, ...] = ()) -> ArchiveSearchResult:
        text = (text or "").strip()
        tag_filter = TagFilter(self.catalog, list(tags))
        has_text = bool(FtsExpression.words(text))
        if not has_text and not tag_filter:
            raise DocumentsError("Gunnar, bitte Suchwörter oder --tag angeben")
        result = ArchiveSearchResult(step=None, filter_notes=tag_filter.notes())
        steps = [(1, lambda: self._step(FtsExpression.all_of(text) if has_text else None,
                                        tag_filter.groups() if tag_filter else None))]
        if has_text:
            steps.append((2, lambda: self._step(FtsExpression.any_of(text), tag_filter.groups() if tag_filter else None)))
        if tag_filter:
            steps.append((3, lambda: self._step(FtsExpression.any_of(text) if has_text else None, tag_filter.widened())))
            steps.append((4, lambda: self._step(self._tag_words_expression(text, tag_filter), None)))
        for number, run in steps:
            result.tried.append(number)
            hits = run()
            if hits:
                result.step, result.hits = number, hits
                break
        return result

    @staticmethod
    def _tag_words_expression(text: str, tag_filter: TagFilter) -> str:
        """step 4: every given tag as a word in the text (one of its spellings) AND all text words,
        everything as prefix"""
        parts = [f"({FtsExpression.any_phrase(spellings)})" for spellings in tag_filter.spellings()]
        if FtsExpression.words(text):
            parts.append(f"({FtsExpression.all_of(text, prefix=True)})")
        return " AND ".join(parts)

    def _step(self, expression: str | None, groups: list[frozenset[str]] | None) -> list[ArchiveSearchHit]:
        allowed = None
        if groups is not None:
            docs = self.repo.with_tags(groups, self.with_versions)
            if expression is None:
                return [ArchiveSearchHit(d, self._summary(d)) for d in reversed(docs)]   # newest first
            allowed = {d.sha256 for d in docs}
            if not allowed:
                return []
        matches = [(sha, snippet, "") for sha, snippet in self.repo.fts(expression)]
        if not self.with_versions:
            matches = self._onto_mains(matches)
        matches = [m for m in matches if allowed is None or m[0] in allowed]
        found = {d.sha256: d for d in self.repo.by_shas([sha for sha, _, _ in matches])}
        return [ArchiveSearchHit(found[sha], snippet, found_in) for sha, snippet, found_in in matches if sha in found]

    def _onto_mains(self, matches: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
        """a hit in a valid version becomes a hit of its main (best rank wins, once per paper)"""
        mains = self.repo.mains()
        result, seen = [], set()
        for sha, snippet, _ in matches:
            main = mains.get(sha, "")
            paper = main or sha
            if paper not in seen:
                seen.add(paper)
                result.append((paper, snippet, sha if main else ""))
        return result

    def _summary(self, d: ArchivedDocument) -> str:
        text = d.summary or d.title
        return text if len(text) <= self.SUMMARY_SNIPPET else text[:self.SUMMARY_SNIPPET - 1] + "…"
