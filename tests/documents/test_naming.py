import datetime as dt
import unittest

from finanzanalyse.documents.document_name import DocumentName
from finanzanalyse.documents.title_slug import TitleSlug


class TitleSlugTest(unittest.TestCase):
    def test_umlauts_spaces_and_symbols(self):
        self.assertEqual(TitleSlug.make("Beitragsrechnung 2027 (Kfz) – Änderung"), "beitragsrechnung-2027-kfz-aenderung")
        self.assertEqual(TitleSlug.make("Größe_Übersicht  ß"), "groesse-uebersicht-ss")
        self.assertEqual(TitleSlug.make("Café Crème"), "cafe-creme")
        self.assertEqual(TitleSlug.make("--a__b--"), "a-b")

    def test_length_cut_at_dash(self):
        slug = TitleSlug.make("wort " * 20)
        self.assertLessEqual(len(slug), TitleSlug.MAX_LENGTH)
        self.assertTrue(slug.endswith("wort"))
        self.assertEqual(len(TitleSlug.make("x" * 80)), TitleSlug.MAX_LENGTH)

    def test_nothing_left(self):
        with self.assertRaises(ValueError):
            TitleSlug.make(" – () ")


class DocumentNameTest(unittest.TestCase):
    def test_parse_and_round_trip(self):
        n = DocumentName.parse("2026-11-26_rechnung_beitrag-2027.pdf")
        self.assertEqual((n.date, n.kind, n.title, n.ext), (dt.date(2026, 11, 26), "rechnung", "beitrag-2027", "pdf"))
        self.assertEqual(n.file_name, "2026-11-26_rechnung_beitrag-2027.pdf")

    def test_build_from_free_text(self):
        n = DocumentName.build(dt.date(2025, 1, 2), "police", "Police Hausrat Ö", ".PDF")
        self.assertEqual(n.file_name, "2025-01-02_police_police-hausrat-oe.pdf")

    def test_violations(self):
        bad = {
            "Rechnung 2027.pdf": "Schema",
            "2026-11-26_rechnung_beitrag 2027.pdf": "Kurztitel",
            "2026-13-01_rechnung_x.pdf": "kein Datum",
            "26-11-2026_rechnung_x.pdf": "kein Datum",
            "2026-11-26_brief_x.pdf": "Art",
            "2026-11-26_rechnung_Beitrag.pdf": "Kurztitel",
            "2026-11-26_rechnung_x.PDF": "Endung",
            "2026-11-26_rechnung_a_b.pdf": "Schema",
            "2026-11-26_rechnung_x": "Schema",
        }
        for name, fragment in bad.items():
            with self.assertRaises(ValueError, msg=name) as cm:
                DocumentName.parse(name)
            self.assertIn(fragment, str(cm.exception), name)


if __name__ == "__main__":
    unittest.main()
