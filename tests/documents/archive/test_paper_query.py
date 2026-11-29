"""PaperFilter / ArchiveRepository.paper_ids (paper semantics, orders, versions collapsed) and
PaperQuery (paging, sorting, full text with the other filters in every step, the deadline state
decided by DeadlineList, only the page loaded). Invented data only."""
from unittest import mock

from documents.archive.paper_case import D, TODAY, PaperCase
from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.archive.archive_search import ArchiveSearch
from finanzanalyse.documents.archive.deadline_list import DeadlineList
from finanzanalyse.documents.archive.folded_snippet import FoldedSnippet
from finanzanalyse.documents.archive.paper_deadline import PaperDeadline
from finanzanalyse.documents.archive.paper_filter import PaperFilter
from finanzanalyse.documents.archive.paper_query import PaperQuery
from finanzanalyse.documents.documents_error import DocumentsError
from finanzanalyse.documents.versions.sender_key import SenderKey


class PaperIdsTest(PaperCase):
    def ids(self, order="date_desc", **kw):
        return self.names(self.repo.paper_ids(PaperFilter(**kw), order))

    def test_orders_and_versions_collapsed(self):
        self.assertEqual(self.ids(), ["c", "e", "a", "b", "d"])
        self.assertEqual(self.ids("date_asc"), ["d", "b", "a", "e", "c"])
        self.assertEqual(self.ids("received_desc"), ["d", "c", "e", "a", "b"])
        self.assertEqual(self.names(self.repo.paper_ids(order="received_desc", limit=2)), ["d", "c"])
        self.assertEqual(sorted(self.names(self.repo.paper_ids(with_versions=True))), ["a", "a2", "b", "c", "d", "e"])
        with self.assertRaises(DocumentsError):
            self.repo.paper_ids(order="zufall")

    def test_the_date_desc_order_is_the_old_list_reversed(self):
        self.assertEqual(self.repo.paper_ids(), [d.sha256 for d in reversed(self.repo.papers())])

    def test_any_file_of_the_paper_counts(self):
        self.assertEqual(self.ids(tag_groups=(frozenset({"mahnung"}),)), ["a"])
        self.assertEqual(self.ids(tag_groups=(frozenset({"mahnung"}), frozenset({"rechnung"}))), ["a"])
        self.assertEqual(self.ids(tag_groups=(frozenset({"mahnung"}), frozenset({"firma"}))), [])
        self.assertEqual(self.ids(akte="haus/zweit"), ["a"])
        self.assertEqual(self.ids(origin="datei"), ["a"])
        self.assertEqual(self.ids(origin="mail"), ["a"])
        self.assertEqual(self.ids(origin="eingang"), ["c"])
        self.assertEqual(self.ids(origin="ohne"), ["e", "b", "d"])
        self.assertEqual(self.ids(has_deadline=True), ["e", "a", "b", "d"])
        self.assertEqual(self.ids(needs_action=True), ["a"])
        self.assertEqual(self.names(self.repo.paper_ids(PaperFilter(needs_action=True), with_versions=True)), ["a2"])

    def test_sender_and_date_are_the_mains(self):
        self.assertEqual(self.ids(sender_key=SenderKey.of("Beispielwerke")), ["a", "b"])
        self.assertEqual(self.ids(sender_key="niemand"), [])
        self.assertEqual(self.ids(date_from=D(2025, 1, 1), date_to=D(2026, 3, 1)), ["a", "b"])
        self.assertEqual(self.ids(date_from=D(2026, 11, 20)), ["c"])     # no datum: eingang is the date
        self.assertEqual(self.ids(date_to=D(2024, 12, 31), has_deadline=True), ["d"])

    def test_bad_filters(self):
        with self.assertRaises(DocumentsError):
            PaperFilter(origin="brieftaube")
        with self.assertRaises(DocumentsError):
            PaperFilter(date_from=D(2026, 2, 1), date_to=D(2026, 1, 1))
        self.assertFalse(PaperFilter())
        self.assertTrue(PaperFilter(needs_action=True))

    def test_dated_papers_and_open_deadlines_unchanged(self):
        self.assertEqual(sorted(self.names(d.sha256 for d in self.repo.dated_papers())), ["a", "b", "d", "e"])
        self.assertEqual(self.repo.open_deadlines(TODAY), DeadlineList.of(self.repo.papers(), TODAY))
        self.assertEqual(DeadlineList.of(self.repo.dated_papers(), TODAY, include_closed=True),
                         DeadlineList.of(self.repo.papers(), TODAY, include_closed=True))
        self.assertEqual(self.names(d.sha256 for d in self.repo.dated_papers(PaperFilter(origin="ohne"))),
                         ["d", "b", "e"])


class PaperDeadlineTest(PaperCase):
    def test_worst_state_and_next_date(self):
        states = {self.name(d.sha256): PaperDeadline.of(d, TODAY) for d in self.repo.papers()}
        self.assertEqual({k: (v.state, v.next_date) for k, v in states.items()}, {
            "a": ("ueberfaellig", D(2026, 12, 1)), "b": ("erledigt", None), "c": (None, None),
            "d": ("bei_eingang_verstrichen", None), "e": ("offen", D(2027, 1, 31))})
        self.assertEqual(PaperDeadline.of(self.repo.find_sha(self.a2), TODAY).state, None, "a version has no entries")


class PaperQueryTest(PaperCase):
    def query(self, **kw):
        kw.setdefault("today", TODAY)
        return PaperQuery(self.repo, self.catalog).run(**kw)

    def test_list_without_text_paged_and_sorted(self):
        page = self.query(limit=2)
        self.assertEqual((page.total, page.pages, page.sort, page.search), (5, 3, "date_desc", None))
        self.assertEqual(self.names(h.document.sha256 for h in page.hits), ["c", "e"])
        page = self.query(offset=4, limit=2, sort="date_asc")
        self.assertEqual(self.names(h.document.sha256 for h in page.hits), ["c"])
        self.assertEqual(self.query(sort="relevance").sort, "date_desc", "relevance needs a text")
        self.assertEqual(self.query(offset=10).hits, [])
        main = self.query(paper_filter=PaperFilter(akte="haus/zweit")).hits[0]
        self.assertEqual((main.document.sha256, main.document.version_count), (self.a, 1))

    def test_tags_without_text_are_a_filter_with_umfasst(self):
        page = self.query(tags=["arbeit"])
        self.assertEqual(self.names(h.document.sha256 for h in page.hits), ["c", "b"])
        self.assertEqual(page.filter_notes, ["arbeit (mit gärtnerei, pflanzen, firma)"])
        self.assertEqual(page.hits[0].snippet, "")
        page = self.query(tags=["arbeit"], paper_filter=PaperFilter(origin="ohne"))
        self.assertEqual(self.names(h.document.sha256 for h in page.hits), ["b"])

    def test_text_hit_in_a_version_shows_the_main_with_parts(self):
        page = self.query(text="Zaehlerstand")
        self.assertEqual((page.total, page.sort, page.search.step), (1, "relevance", 1))
        hit = page.hits[0]
        self.assertEqual((hit.document.sha256, hit.found_in), (self.a, self.a2))
        self.assertIn(("Zählerstand", True), hit.snippet_parts)
        self.assertIn("[Zählerstand]", hit.snippet)

    def test_literal_brackets_are_no_highlight(self):
        hit = self.query(text="Kündigungsfrist").hits[0]
        self.assertIn(("Kündigungsfrist", True), hit.snippet_parts)
        self.assertTrue(any("[Anlage 2]" in text and not flag for text, flag in hit.snippet_parts), hit.snippet_parts)
        self.assertEqual("".join(t for t, _ in hit.snippet_parts).count("["), 1)

    def test_text_with_filters_and_date_order(self):
        relevance = self.query(text="Strom")
        self.assertEqual(sorted(self.names(h.document.sha256 for h in relevance.hits)), ["a", "c"])
        dated = self.query(text="Strom", sort="date_asc")
        self.assertEqual(self.names(h.document.sha256 for h in dated.hits), ["a", "c"])
        self.assertEqual(self.names(h.document.sha256 for h in self.query(text="Strom", sort="date_desc").hits),
                         ["c", "a"])
        only = self.query(text="Strom", paper_filter=PaperFilter(origin="eingang"))
        self.assertEqual((only.total, self.names(h.document.sha256 for h in only.hits)), (1, ["c"]))
        paged = self.query(text="Strom", sort="date_asc", offset=1, limit=1)
        self.assertEqual((paged.total, self.names(h.document.sha256 for h in paged.hits)), (2, ["c"]))

    def test_the_filters_apply_in_every_step_including_step_4(self):
        free = self.query(text="Gebühren", tags=["rechnung"])
        self.assertEqual((free.search.step, self.names(h.document.sha256 for h in free.hits)), (4, ["c"]))
        fenced = self.query(text="Gebühren", tags=["rechnung"], paper_filter=PaperFilter(origin="mail"))
        self.assertEqual((fenced.search.step, fenced.search.tried, fenced.total), (None, [1, 2, 3, 4], 0))
        # step 1 would find a, the filter allows only c: the search goes on to the step that finds c
        widened = self.query(text="Strom", tags=["rechnung"], paper_filter=PaperFilter(origin="eingang"))
        self.assertEqual((widened.search.step, self.names(h.document.sha256 for h in widened.hits)), (4, ["c"]))

    def test_state_is_decided_by_deadline_list(self):
        def state(value, **kw):
            return self.names(h.document.sha256 for h in self.query(state=value, **kw).hits)
        self.assertEqual(state("offen"), ["e", "a"])
        self.assertEqual(state("ueberfaellig"), ["a"])
        self.assertEqual(state("erledigt"), ["b"])
        self.assertEqual(state("offen", text="Strom"), ["a"])
        self.assertEqual(state("offen", paper_filter=PaperFilter(origin="ohne")), ["e"])
        self.assertEqual(self.names(h.document.sha256 for h in self.query(state="offen", today=D(2026, 11, 1)).hits),
                         ["e", "a"])
        open_papers = {e.document.main_sha or e.document.sha256 for e in self.repo.open_deadlines(TODAY)}
        self.assertEqual(set(h.document.sha256 for h in self.query(state="offen").hits), open_papers)

    def test_only_the_page_is_loaded(self):
        repo = self.repo
        with mock.patch.object(ArchiveRepository, "by_shas", autospec=True, side_effect=ArchiveRepository.by_shas) as loads, \
                mock.patch.object(ArchiveRepository, "fts_snippets", autospec=True,
                                  side_effect=ArchiveRepository.fts_snippets) as snippets, \
                mock.patch.object(ArchiveRepository, "transcripts", autospec=True) as transcripts:
            page = PaperQuery(repo, self.catalog).run("Strom", sort="date_desc", limit=1, today=TODAY)
            PaperQuery(repo, self.catalog).run("", limit=2, today=TODAY)
        self.assertEqual(page.total, 2)
        self.assertEqual([len(c.args[1]) for c in loads.call_args_list], [1, 2])
        self.assertEqual([list(c.args[2]) for c in snippets.call_args_list], [[self.c]])
        transcripts.assert_not_called()

    def test_bad_arguments(self):
        for kw in ({"sort": "zufall"}, {"state": "vielleicht"}, {"offset": -1}, {"limit": 0}):
            with self.subTest(**kw), self.assertRaises(DocumentsError):
                self.query(**kw)


class SearchSplitTest(PaperCase):
    """search() = rank() + hits() over everything: the old result"""
    def test_search_equals_rank_and_hits(self):
        search = ArchiveSearch(self.repo, self.catalog)
        for text, tags in (("Strom", []), ("Gebühren", ["rechnung"]), ("", ["arbeit"]), ("Zaehlerstand", [])):
            with self.subTest(text=text, tags=tags):
                result = search.search(text, tags)
                ranking = search.rank(text, tags)
                self.assertEqual([(h.document.sha256, h.snippet, h.found_in) for h in result.hits],
                                 [(h.document.sha256, h.snippet, h.found_in)
                                  for h in search.hits(ranking.ranked, ranking.expression)])
                self.assertEqual([h.document.sha256 for h in result.hits], [s for s, _ in ranking.ranked])

    def test_parts_of_a_folded_excerpt(self):
        raw = f"{FoldedSnippet.ELLIPSIS}Herr {FoldedSnippet.OPEN}Mueller{FoldedSnippet.CLOSE} [Akte]"
        original = "Sehr geehrter Herr Müller [Akte] usw"
        self.assertEqual(FoldedSnippet.restore(raw, original), "…Herr [Müller] [Akte]")
        self.assertEqual(FoldedSnippet.parts(raw, original), (("…Herr ", False), ("Müller", True), (" [Akte]", False)))
