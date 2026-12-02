"""'dokumente liste / suche / zeige' and the classification: --wichtig-ab, --kategorie, --nach-wichtigkeit, the
' W8' mark of a line and the rows of 'zeige' (invented documents, temporary data dir)."""
import datetime as dt
import json
import unittest

from documents.archive.archive_case import ArchiveCase, header_for
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_stamp import ClassificationStamp

DAY = dt.date(2026, 11, 20)


class ClassificationDisplayTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.plain = self.add(b"plain", "plain", "Ohne Einstufung", None)
        self.high = self.add(b"high", "high", "Lohnbescheinigung", Classification(8, "steuer", "lohnsteuer"), "api")
        self.low = self.add(b"low", "low", "Werbung Pizza", Classification(2, "wohnen", "versorgung"), "api")
        self.hand = self.add(b"hand", "hand", "Bescheid", Classification(9, "steuer", "einkommensteuer"), None)

    def add(self, content, slug, title, classification, source=None):
        header = header_for(content, datum=DAY, titel=title, absender="Beispiel AG")
        if classification is not None and source == "api":
            header = ClassificationStamp.program(header, classification, "api", "modell-x", DAY)
        elif classification is not None:
            header = ClassificationStamp.hand(header, wichtigkeit=classification.wichtigkeit,
                                              kategorie=classification.kategorie,
                                              unterkategorie=classification.unterkategorie)
        doc = self.store.add(self.source(content, f"{slug}.pdf"), header, f"Text {title}", slug)
        self.index().refresh()
        return doc

    def lines(self, *argv):
        code, out, err = self.cli("dokumente", *argv)
        self.assertEqual(code, 0, err)
        return out

    def test_line_shows_importance_only_when_set(self):
        out = self.lines("liste")
        self.assertTrue(any(l.endswith("Beispiel AG - Ohne Einstufung") for l in out.splitlines()))
        self.assertTrue(any(l.endswith("Beispiel AG - Lohnbescheinigung W8") for l in out.splitlines()))
        self.assertTrue(any(l.endswith("Beispiel AG - Bescheid W9") for l in out.splitlines()))

    def test_filter_by_importance(self):
        out = self.lines("liste", "--wichtig-ab", "8")
        self.assertIn("Wichtigkeit ab 8", out)
        self.assertIn("Lohnbescheinigung", out)
        self.assertIn("Bescheid", out)
        self.assertNotIn("Pizza", out)
        self.assertNotIn("Ohne Einstufung", out)

    def test_filter_by_category_main_and_sub(self):
        main = self.lines("liste", "--kategorie", "steuer")
        self.assertIn("Lohnbescheinigung", main)
        self.assertIn("Bescheid", main)
        self.assertNotIn("Pizza", main)
        sub = self.lines("liste", "--kategorie", "steuer/lohnsteuer")
        self.assertIn("Lohnbescheinigung", sub)
        self.assertNotIn("Bescheid  ", sub)
        self.assertNotIn("Pizza", sub)

    def test_unknown_category_and_importance_are_refused_with_the_possible_values(self):
        code, _, err = self.cli("dokumente", "liste", "--kategorie", "gibtsnicht")
        self.assertNotEqual(code, 0)
        self.assertIn("steuer/lohnsteuer", err)
        code, _, err = self.cli("dokumente", "liste", "--wichtig-ab", "11")
        self.assertNotEqual(code, 0)
        self.assertIn("1 bis 10", err)

    def test_sort_by_importance(self):
        out = self.lines("liste", "--nach-wichtigkeit")
        positions = [out.index(t) for t in ("Bescheid", "Lohnbescheinigung", "Pizza", "Ohne Einstufung")]
        self.assertEqual(positions, sorted(positions))

    def test_search_filters_and_sorts(self):
        out = self.lines("suche", "Text", "--wichtig-ab", "5", "--nach-wichtigkeit")
        self.assertNotIn("Pizza", out)
        self.assertLess(out.index("Bescheid"), out.index("Lohnbescheinigung"))
        sub = self.lines("suche", "Text", "--kategorie", "wohnen/versorgung")
        self.assertIn("Pizza", sub)
        self.assertNotIn("Lohnbescheinigung", sub)

    def test_show_rows_and_json(self):
        out = self.lines("zeige", self.high.sha256[:8])
        self.assertIn("Wichtigkeit", out)
        self.assertIn("8 (Modell)", out)
        self.assertIn("Steuer / Lohnsteuer (steuer/lohnsteuer) (Modell)", out)
        hand = self.lines("zeige", self.hand.sha256[:8])
        self.assertIn("9 (von Hand)", hand)
        plain = self.lines("zeige", self.plain.sha256[:8])
        self.assertNotIn("Wichtigkeit", plain)
        data = json.loads(self.lines("zeige", self.high.sha256[:8], "--json"))
        self.assertEqual((data["wichtigkeit"], data["kategorie"], data["unterkategorie"], data["einstufung"]),
                         (8, "steuer", "lohnsteuer", "api"))


if __name__ == "__main__":
    unittest.main()
