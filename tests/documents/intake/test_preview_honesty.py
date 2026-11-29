"""The preview says what it cannot check (review M5): files for the API with pages without a text layer -
scans, photos, image pages - cannot be checked for being a bank statement; they are their own group with
count, pages and (detailed / JSON) paths. A preview where files would fail is no success: exit code 1 and
the top-level JSON key 'wuerde_scheitern' (MINOR 32). Invented data only."""
import json

from PIL import Image

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.intake.intake_report_text import IntakeReportText


class WithoutTextLayerTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.zone.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 30), "white").save(self.zone / "foto.png")
        StatementPdfWriter().write(self.zone / "brief_mit_scan.pdf",
                                   [[(50, 60, "Erfundener Brief mit Anlage")], []])
        self.drop("notiz.txt", "Erfundene Notiz.\n")

    def test_the_group_is_named_in_text_and_json(self):
        out = self.run_ok("dokumente", "intake", "--dry-run")
        self.assertIn("ohne Textschicht - nicht auf Bankunterlage prüfbar, gingen an die API: 2 Datei(en) mit "
                      "2 Seite(n) ohne Text:", out)
        self.assertIn("inbox/dokumente/foto.png", out)
        self.assertIn("inbox/dokumente/brief_mit_scan.pdf", out)
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["wuerde_scheitern"]), (0, 0))
        self.assertEqual(sorted(p.rsplit("/", 1)[-1] for p in data["ohne_textschicht"]),
                         ["brief_mit_scan.pdf", "foto.png"])
        pages = {f["quelle"].rsplit("/", 1)[-1]: f["seiten_ohne_text"] for f in data["dateien"]}
        self.assertEqual(pages, {"brief_mit_scan.pdf": 1, "foto.png": 1, "notiz.txt": 0})

    def test_local_files_are_not_in_the_group(self):
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json", "--lokal")
        self.assertEqual(json.loads(out)["ohne_textschicht"], [])


class CompactPreviewTest(IntakeCase):
    """MINOR 10: above IntakeReportText.COMPACT_ABOVE files the preview has no line per file - it must
    still name the files that would fail and the refused bank statements"""
    def test_failing_and_refused_files_are_named(self):
        for i in range(IntakeReportText.COMPACT_ABOVE + 1):
            self.put(self.outside / f"notiz_{i:02}.txt", f"Erfundene Notiz Nummer {i}.\n")
        self.put(self.outside / "kaputt.pdf", b"%PDF-1.4 kein echtes pdf")
        self.put(self.outside / "Kontoauszuege erfunden" / "auszug.txt", "Erfundener Auszug.\n")
        code, out, err = self.finanz("dokumente", "intake", str(self.outside), "--dry-run")
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("notiz_00.txt", out, "still compact")
        self.assertRegex(out, r"kaputt\.pdf: .*PDF lässt sich nicht lesen")
        self.assertIn("    abgelehnt: auszug.txt - '--ausfuehrlich' nennt alle mit Grund", out)


if __name__ == "__main__":
    import unittest
    unittest.main()
