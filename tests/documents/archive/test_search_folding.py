"""Full-text search treats German spellings as equal (TextFolding, the same as for tags):
müller/mueller, straße/strasse, gärtnerei/gaertnerei find each other - also after a reindex."""
from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import CATALOG, content
from finanzanalyse.documents.archive.archive_search import ArchiveSearch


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

    def test_refresh(self):
        self.index().refresh(quiet=True)
        self.check()

    def test_reindex(self):
        self.index().rebuild()
        self.check()
