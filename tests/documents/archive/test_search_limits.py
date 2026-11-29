"""Limits of the full-text search against crafted texts: at most 12 distinct words (a repeated word counts
once), the excerpt of a document with too many hits is left out instead of taking seconds to hours
(SnippetCost), a spent SnippetBudget leaves the further excerpts out, and the excerpt pieces for the page
carry no transcript page markers while the CLI text keeps them. Invented data only."""
import time

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.archive.archive_search import ArchiveSearch
from finanzanalyse.documents.archive.folded_snippet import FoldedSnippet
from finanzanalyse.documents.archive.fts_expression import FtsExpression
from finanzanalyse.documents.archive.paper_query import PaperQuery
from finanzanalyse.documents.archive.snippet_budget import SnippetBudget
from finanzanalyse.documents.archive.snippet_cost import SnippetCost
from finanzanalyse.documents.archive.tag_catalog import TagCatalog
from finanzanalyse.documents.documents_error import DocumentsError

O, C, E = FoldedSnippet.OPEN, FoldedSnippet.CLOSE, FoldedSnippet.ELLIPSIS
CRAFTED = " ".join(["a"] * 20_000)          # the reviewer's document: one short word 20,000 times


class SearchWordsTest(ArchiveCase):
    def test_repeated_words_count_once(self):
        self.assertEqual(FtsExpression.words("Strom strom STROM Rechnung strom"), ["Strom", "Rechnung"])
        self.assertEqual(FtsExpression.words(" ".join(["a"] * 50)), ["a"])
        self.assertEqual(FtsExpression.words("a a*"), ["a", "a*"], "a prefix is another search")
        self.assertEqual(FtsExpression.all_of("a a a"), '"a"')

    def test_at_most_twelve_distinct_words(self):
        twelve = " ".join(f"wort{n}" for n in range(12))
        self.assertEqual(len(FtsExpression.words(twelve + " wort0 WORT1")), 12)
        with self.assertRaises(DocumentsError) as cm:
            FtsExpression.words(twelve + " wort12")
        self.assertIn("höchstens 12 verschiedene Wörter", str(cm.exception))
        self.assertIn("13", str(cm.exception))

    def test_the_cli_names_the_limit(self):
        self.put(b"erfunden", text="Strom")
        self.index().refresh()
        code, out, err = self.finanz("dokumente", "suche", *(f"wort{n}" for n in range(13)))
        self.assertNotEqual(code, 0)
        self.assertIn("höchstens 12 verschiedene Wörter", out + err)
        code, out, err = self.finanz("dokumente", "suche", *(["Strom"] * 30))
        self.assertEqual(code, 0, out + err)
        self.assertIn("[Strom]", out)

    def test_terms_of_an_expression(self):
        self.assertEqual(FtsExpression.terms(FtsExpression.any_of("müller K-1")),
                         [("müller", True), ("mueller", True), ("K-1", True)])
        self.assertEqual(FtsExpression.terms(FtsExpression.all_of("strom")), [("strom", False)])


class SnippetCostTest(ArchiveCase):
    def test_counts_hits_per_column_squared(self):
        cost = SnippetCost(FtsExpression.any_of("strom"))
        self.assertEqual(cost.of(["Strom und Stromzähler", "", None, "Ström"]), 4 + 1)
        self.assertEqual(SnippetCost(FtsExpression.all_of("strom")).of(["Strom Stromzähler"]), 1)
        self.assertFalse(cost.too_high(["Strom " * 3000]))
        self.assertTrue(cost.too_high(["Strom " * 3200]))
        self.assertTrue(SnippetCost(FtsExpression.all_of("a")).too_high([CRAFTED]))


class CraftedTranscriptTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.crafted = self.put(b"erfunden lang", slug="lang", name="Lang.pdf", titel="Langer Text", text=CRAFTED)
        self.normal = self.put(b"erfunden normal", slug="normal", name="Normal.pdf", titel="Normaler Brief",
                               text="Ein ganz normaler Brief mit a und b.")
        self.index().refresh()

    def search(self, text):
        return ArchiveSearch(self.repo, TagCatalog.from_data({})).search(text)

    def test_a_crafted_transcript_costs_its_excerpt_not_the_search(self):
        for text in ("a", "a " * 50, "a b c"):
            started = time.monotonic()
            result = self.search(text)
            self.assertLess(time.monotonic() - started, 1.0, text)
            hits = {h.document.sha256: h for h in result.hits}
            self.assertEqual(set(hits), {self.crafted.sha256, self.normal.sha256}, text)
            self.assertEqual((hits[self.crafted.sha256].snippet, hits[self.crafted.sha256].snippet_parts), ("", ()))
            self.assertIn("[a]", hits[self.normal.sha256].snippet)
            self.assertIn(("a", True), hits[self.normal.sha256].snippet_parts)

    def test_fts_still_lists_every_match(self):
        found = dict(self.repo.fts(FtsExpression.all_of("a")))
        self.assertEqual(found[self.crafted.sha256], "")
        self.assertIn("[a]", found[self.normal.sha256])


class SnippetBudgetTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.docs = [self.put(f"erfunden {n}".encode(), slug=f"brief-{n}", name=f"B{n}.pdf", titel=f"Brief {n}",
                              text=f"Strom Abrechnung Nummer {n}") for n in range(4)]
        self.index().refresh()
        self.shas = [d.sha256 for d in self.docs]

    def test_no_budget_and_an_ample_one_give_every_excerpt(self):
        expression = FtsExpression.all_of("Strom")
        plain = self.repo.fts_snippets(expression, self.shas)
        self.assertEqual(self.repo.fts_snippets(expression, self.shas, SnippetBudget(60)), plain)
        self.assertTrue(all("[Strom]" in plain[sha].text for sha in self.shas))

    def test_a_spent_budget_leaves_the_further_excerpts_out_in_the_order_given(self):
        ticks = iter([0.0, 0.0, 0.5, 1.5, 2.0, 3.0])        # creation, then one look per document
        budget = SnippetBudget(1.0, clock=lambda: next(ticks))
        order = list(reversed(self.shas))
        snippets = self.repo.fts_snippets(FtsExpression.all_of("Strom"), order, budget)
        self.assertEqual(set(snippets), set(self.shas), "every match keeps its place")
        self.assertEqual([bool(snippets[sha].text) for sha in order], [True, True, False, False])
        self.assertEqual(snippets[order[2]].parts, ())

    def test_paper_query_passes_the_budget(self):
        query = PaperQuery(self.repo, TagCatalog.from_data({}))
        full = query.run("Strom")
        self.assertTrue(all(h.snippet_parts for h in full.hits))
        none = query.run("Strom", snippet_budget=SnippetBudget(0))
        self.assertEqual([h.document.sha256 for h in none.hits], [h.document.sha256 for h in full.hits])
        self.assertTrue(all(h.snippet_parts == () for h in none.hits))


class PageMarkerPartsTest(ArchiveCase):
    ORIGINAL = "Erste Seite Text\n\n<!-- Seite 2 -->\n\nZweite Seite mit Strom"

    def check(self, raw, original=ORIGINAL):
        parts = FoldedSnippet.parts(raw, original)
        text = "".join(t for t, _ in parts)
        self.assertNotIn("<!--", text)
        self.assertNotIn("-->", text)
        self.assertTrue(all(t for t, _ in parts), parts)
        return parts

    def test_whole_marker_with_a_highlight_inside(self):
        raw = f"{E}Text\n\n<!-- {O}Seite{C} 2 -->\n\nZweite {O}Seite{C} mit{E}"
        self.assertEqual(FoldedSnippet.restore(raw, self.ORIGINAL), "…Text\n\n<!-- [Seite] 2 -->\n\nZweite [Seite] mit…")
        self.assertEqual(self.check(raw), (("…Text\n\n\n\nZweite ", False), ("Seite", True), (" mit…", False)))

    def test_marker_cut_at_either_end(self):
        self.assertEqual(self.check(f"{E}Seite 2 -->\n\nZweite Seite mit {O}Strom{C}"),
                         (("…\n\nZweite Seite mit ", False), ("Strom", True)))
        self.assertEqual(self.check(f"Erste {O}Seite{C} Text\n\n<!-- Seite{E}"),
                         (("Erste ", False), ("Seite", True), (" Text\n\n…", False)))
        self.assertEqual(self.check(f"{E}2 -->\n\n{O}Zweite{C}"), (("…\n\n", False), ("Zweite", True)))

    def test_marker_variants_and_the_folded_column(self):
        original = "Herr Müller\n<!--   seite 3 von 4 -->\nMüller zahlt"
        raw = f"Herr Mueller\n<!--   seite 3 von 4 -->\n{O}Mueller{C} zahlt"      # cut from the folded copy
        self.assertEqual(self.check(raw, original), (("Herr Müller\n\n", False), ("Müller", True), (" zahlt", False)))

    def test_excerpt_not_found_in_the_original_loses_whole_markers_only(self):
        self.assertEqual(self.check(f"anders <!-- Seite 9 --> {O}Strom{C}", "ganz anderer Text"),
                         (("anders  ", False), ("Strom", True)))

    def test_without_markers_the_pieces_are_unchanged(self):
        raw = f"{E}Herr {O}Müller{C}{O}Müller{C} [Akte]"
        self.assertEqual(FoldedSnippet.parts(raw, "Herr MüllerMüller [Akte]"),
                         (("…Herr ", False), ("Müller", True), ("Müller", True), (" [Akte]", False)))

    def test_through_the_search(self):
        doc = self.put(b"erfunden seiten", text="<!-- Seite 1 -->\n\nStrom Rechnung\n\n<!-- Seite 2 -->\n\nSeite zwei")
        self.index().refresh()
        hit = ArchiveSearch(self.repo, TagCatalog.from_data({})).search("seite").hits[0]
        self.assertEqual(hit.document.sha256, doc.sha256)
        self.assertIn("<!-- [Seite] 1 -->", hit.snippet, "the CLI text keeps the markers")
        self.assertNotIn("<!--", "".join(t for t, _ in hit.snippet_parts))
        self.assertIn(("Seite", True), hit.snippet_parts, "the word in the text stays highlighted")
