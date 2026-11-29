"""The text-identical shortcut (review M6, M7): a file with the same text fingerprint is stored as a version
without an API call only when it is provably the same paper - same page count, a text layer on every page
of both files, a substantial text layer on both (not only a scan-app footer), the same annotations
(form field values) - and no nicht_fassung_von separates documents of
that text. Everything else goes the normal way (API). A copy of a nur_lokal document stays nur_lokal
(review MINOR 13). Invented data only."""
import json
from pathlib import Path

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.intake.paper_shape import PaperShape
from finanzanalyse.documents.intake.file_inspection import FileInspection

LINES = ["Beispielwerke GmbH, Musterweg 1, 12345 Musterstadt", "Rechnung Nr. R-2026-0815 vom 14.11.2026",
         "Kundennummer K-4711, Vertragskonto 990011", "Position 1: Erfundene Leistung im November 12,34 EUR",
         "Position 2: Erfundene Pauschale fuer Wartung 5,66 EUR", "Summe brutto 18,00 EUR, zahlbar bis 01.12.2026",
         "Bitte geben Sie bei der Zahlung die Rechnungsnummer an. Vielen Dank fuer Ihren Auftrag."]


def form_pdf(path: Path, lines: list[str], values: dict[str, str]) -> Path:
    """one page with the text in the content stream and each value as a filled AcroForm text widget"""
    content = b"\n".join(b"BT /F1 9 Tf 1 0 0 1 40 %d Tm (" % (800 - 20 * i) + t.encode("cp1252") + b") Tj ET"
                         for i, t in enumerate(lines))
    widgets = [f"<< /Type /Annot /Subtype /Widget /FT /Tx /T ({name}) /V ({value}) /Rect [160 {700 - 20 * i} 360 "
               f"{714 - 20 * i}] /P 5 0 R >>".encode("cp1252") for i, (name, value) in enumerate(values.items())]
    refs = " ".join(f"{6 + i} 0 R" for i in range(len(widgets)))
    objs = [f"<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [{refs}] >> >>".encode(),
            b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents 4 0 R /Annots [{refs}] >>".encode(), *widgets]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return path


class TextShortcutTest(IntakeCase):
    def write(self, name: str, shift: float, empty_pages: int = 0) -> Path:
        path = self.outside / name
        page = [(50 + shift, 60 + 20 * i, t) for i, t in enumerate(LINES)]
        return StatementPdfWriter().write(path, [page] + [[] for _ in range(empty_pages)])

    def preview(self, *paths: Path) -> list[dict]:
        _, out, _ = self.finanz("dokumente", "intake", *map(str, paths), "--dry-run", "--json")
        return json.loads(out)["dateien"]

    def test_the_same_paper_still_takes_the_shortcut(self):
        main = self.write("a.pdf", 0)
        self.run_ok("dokumente", "intake", str(main))
        copy = self.write("b.pdf", 7)
        self.run_ok("dokumente", "intake", str(copy))
        self.assertEqual(self.api_names(), ["a.pdf"])
        self.assertEqual(self.sidecar(self.sha(copy)).header.fassung_von, self.sha(main))

    def test_a_letter_with_image_only_pages_goes_to_the_api(self):
        """M6 l2: 1 page vs. the same letter with 2 pages without text"""
        self.run_ok("dokumente", "intake", str(self.write("brief.pdf", 0)))
        attached = self.write("brief_mit_anlage.pdf", 7, empty_pages=2)
        files = self.preview(attached)
        self.assertEqual(files[0]["vorschau"], "neu")
        self.assertIn("normaler Weg", files[0]["hinweis"])
        self.run_ok("dokumente", "intake", str(attached))
        self.assertEqual(self.api_names(), ["brief.pdf", "brief_mit_anlage.pdf"])
        self.assertEqual(self.sidecar(self.sha(attached)).header.fassung_von, "")

    def test_in_one_run_a_different_page_count_is_not_a_version(self):
        a, b = self.write("a.pdf", 0), self.write("b.pdf", 7, empty_pages=1)
        self.assertEqual([f["vorschau"] for f in self.preview(a, b)], ["neu", "neu"])
        self.run_ok("dokumente", "intake", str(a), str(b))
        self.assertEqual(self.api_names(), ["a.pdf", "b.pdf"])

    def test_a_filled_form_is_not_a_version_of_the_blank_one(self):
        """M6 l1: the values live in form fields, not in the text layer"""
        blank = form_pdf(self.outside / "leer.pdf", LINES, {})
        filled = form_pdf(self.outside / "ausgefuellt.pdf", LINES, {"Name": "Erika Beispiel", "Nr": "KV-1"})
        shape = lambda p: PaperShape.of(p, FileInspection.of(p, api=False))      # noqa: E731
        self.assertEqual(FileInspection.of(blank, api=False).local_text, FileInspection.of(filled, api=False).local_text)
        self.assertFalse(shape(filled).same_paper_as(shape(blank)))
        self.run_ok("dokumente", "intake", str(blank))
        self.run_ok("dokumente", "intake", str(filled))
        self.assertEqual(self.api_names(), ["leer.pdf", "ausgefuellt.pdf"])
        same = form_pdf(self.outside / "ausgefuellt_kopie.pdf", LINES + [" "], {"Name": "Erika Beispiel", "Nr": "KV-1"})
        self.assertTrue(shape(same).same_paper_as(shape(filled)), "the same values: the same paper")

    def test_a_separation_forbids_the_shortcut_for_a_third_copy(self):
        """M7: Gunnar separated b from a - a third file of that text goes the normal way"""
        a, b = self.write("a.pdf", 0), self.write("b.pdf", 7)
        self.run_ok("dokumente", "intake", str(a))
        self.run_ok("dokumente", "intake", str(b))
        self.run_ok("dokumente", "dubletten", "trennen", self.sha(b)[:8], self.sha(a)[:8])
        third = self.write("c.pdf", 3)
        files = self.preview(third)
        self.assertEqual(files[0]["vorschau"], "neu")
        self.assertIn("als verschieden vermerkt", files[0]["hinweis"])
        self.run_ok("dokumente", "intake", str(third))
        self.assertEqual(self.api_names(), ["a.pdf", "c.pdf"])
        self.assertEqual(self.sidecar(self.sha(third)).header.fassung_von, "")

    def test_two_scans_sharing_only_a_footer_go_the_normal_way(self):
        """a scan app prints the same footer on every page: same fingerprint, a text layer on every page -
        but too few words per page to prove the same paper (PaperShape.MIN_WORDS_PER_PAGE)"""
        footer = "Erstellt mit BeispielScanPro App - Scanbeispiel-Kennung 0123456789"   # 8 words, enough characters
        pages = lambda shift: [[(50 + shift, 800, footer)] for _ in range(4)]      # noqa: E731
        a = StatementPdfWriter().write(self.outside / "scan_a.pdf", pages(0))
        b = StatementPdfWriter().write(self.outside / "scan_b.pdf", pages(7))
        shape = lambda p: PaperShape.of(p, FileInspection.of(p, api=False))      # noqa: E731
        self.assertEqual((shape(a).pages, shape(a).pages_without_text), (4, 0))
        self.assertFalse(shape(a).substantial)
        self.assertEqual([f["vorschau"] for f in self.preview(a, b)], ["neu", "neu"])
        self.run_ok("dokumente", "intake", str(a))
        files = self.preview(b)
        self.assertEqual(files[0]["vorschau"], "neu")
        self.assertIn("Wörter je Seite", files[0]["hinweis"])
        self.run_ok("dokumente", "intake", str(b))
        self.assertEqual(self.api_names(), ["scan_a.pdf", "scan_b.pdf"])
        self.assertEqual(self.sidecar(self.sha(b)).header.fassung_von, "")

    def test_a_text_identical_pair_with_a_full_text_layer_takes_the_shortcut(self):
        """two pages of real text each: well above the minimum, stored as a version without a call"""
        page = lambda shift: [(50 + shift, 60 + 20 * i, t) for i, t in enumerate(LINES)]      # noqa: E731
        a = StatementPdfWriter().write(self.outside / "zwei_a.pdf", [page(0), page(0)])
        b = StatementPdfWriter().write(self.outside / "zwei_b.pdf", [page(7), page(7)])
        self.assertGreaterEqual(PaperShape.of(a, FileInspection.of(a, api=False)).words_per_page,
                                PaperShape.MIN_WORDS_PER_PAGE)
        self.run_ok("dokumente", "intake", str(a), str(b))
        self.assertEqual(self.api_names(), ["zwei_a.pdf"])
        self.assertEqual(self.sidecar(self.sha(b)).header.fassung_von, self.sha(a))

    def test_a_copy_of_a_local_document_stays_local(self):
        """MINOR 13: the copy of a nur_lokal paper must not reach the API through 'transkribieren'"""
        main = self.write("geheim.pdf", 0)
        self.run_ok("dokumente", "intake", str(main), "--lokal")
        copy = self.write("geheim_kopie.pdf", 7)
        self.run_ok("dokumente", "intake", str(copy))
        header = self.sidecar(self.sha(copy)).header
        self.assertEqual((header.fassung_von, header.nur_lokal), (self.sha(main), True))
        self.assertEqual(self.api_names(), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
