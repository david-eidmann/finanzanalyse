"""'papierkram eingang' and raw scanner feeds: a feed (Scan*.pdf, only full-page images) in the quick inbox or its
lokal/ never goes to the intake as one document - it is named as its own way and stays for 'papierkram scan
lauf'; a PDF that only carries the name is no feed and goes the usual way. Invented data only."""
from automation.test_eingang import EingangCase
from documents.scan.synthetic_scan import SyntheticScan


class ScanFeedRouteTest(EingangCase):
    def test_feeds_stay_for_scan_lauf(self):
        scan = SyntheticScan(dpi=40, noise=False)
        scan.pdf(self.quick / "Scan2026-01-05_101500.pdf", [scan.text_page(), scan.blank_page()])
        scan.pdf(self.quick / "lokal" / "Scan2026-01-05_111500.pdf", [scan.text_page(lines=9)])
        self.pdf(self.quick / "Scan2026-01-05_brief.pdf", "Ein Brief mit Textschicht", "Zweite Zeile")
        preview = self.eingang("--dry-run")
        routes = self.routes(preview)
        self.assertEqual("scan_stapel", routes["Scan2026-01-05_101500.pdf"])
        self.assertEqual("scan_stapel", routes["Scan2026-01-05_111500.pdf"])
        self.assertEqual("archiv_api", routes["Scan2026-01-05_brief.pdf"])
        code, out, err = self.cli("eingang", "--dry-run")
        self.assertIn("Scan-Stapel - wird von 'papierkram scan lauf' verarbeitet (2)", out)
        data = self.eingang()
        self.assertEqual("scan_stapel", self.routes(data)["Scan2026-01-05_101500.pdf"])
        self.assertEqual({"Scan2026-01-05_101500.pdf", "lokal/Scan2026-01-05_111500.pdf"}, set(self.quick_tree()))
        self.assertEqual(["Scan2026-01-05_brief.pdf"], self.api_names())
