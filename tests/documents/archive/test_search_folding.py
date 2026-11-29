"""Full-text search treats German spellings as equal (TextFolding, the same as for tags):
müller/mueller, straße/strasse, gärtnerei/gaertnerei find each other - also after a reindex."""
from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import CATALOG, content
from finanzanalyse.documents.archive.archive_search import ArchiveSearch
from finanzanalyse.documents.archive.folded_snippet import FoldedSnippet


class SearchFoldingTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.put(content(1), slug="umlaut", titel="Rechnung Müller", absender="Gärtnerei Beispiel",
                 text="Lieferung an Beispielstraße 5.")
        self.put(content(2), slug="ascii", titel="Angebot Mueller", absender="Gaertnerei Muster",
                 text="Abholung in der Musterstrasse 7.")
        self.put(content(3), slug="anders", titel="Bescheid", text="Nichts davon.")

    def found(self, text):
        result = ArchiveSearch(self.repo, CATALOG).search(text)
        return sorted(h.document.title for h in result.hits)

    def check(self):
        both = ["Angebot Mueller", "Rechnung Müller"]
        for word in ("müller", "mueller", "Müller", "MUELLER", "gärtnerei", "gaertnerei", "gärt*"):
            self.assertEqual(self.found(word), both, word)
        self.assertEqual(self.found("beispielstrasse"), ["Rechnung Müller"])
        self.assertEqual(self.found("musterstraße"), ["Angebot Mueller"])
        self.assertEqual(self.found("muller"), ["Rechnung Müller"], "diacritics dropped as before")

    def snippets(self, text):
        self.index().refresh(quiet=True)
        return {h.document.title: h.snippet for h in ArchiveSearch(self.repo, CATALOG).search(text).hits}

    def test_the_excerpt_shows_the_document_spelling_not_the_folded_one(self):
        self.assertIn("[Beispielstraße]", self.snippets("beispielstrasse")["Rechnung Müller"])
        hits = self.snippets("mueller")
        self.assertIn("[Müller]", hits["Rechnung Müller"])
        self.assertNotIn("Mueller", hits["Rechnung Müller"])
        self.assertIn("[Mueller]", hits["Angebot Mueller"])

    def test_restore_maps_highlights_and_keeps_brackets_of_the_text(self):
        s = FoldedSnippet
        original = "Titel\n[leere Seite] Straße Grüße"
        raw = f"{s.ELLIPSIS}[leere Seite] {s.OPEN}Strasse{s.CLOSE} {s.OPEN}Gruesse{s.CLOSE}"
        self.assertEqual(s.restore(raw, original), "…[leere Seite] [Straße] [Grüße]")
        self.assertEqual(s.restore(f"{s.OPEN}Titel{s.CLOSE}{s.ELLIPSIS}", original), "[Titel]…")

    def test_refresh(self):
        self.index().refresh(quiet=True)
        self.check()

    def test_reindex(self):
        self.index().rebuild()
        self.check()
