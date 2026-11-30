"""--lokal stores files without a local text (a scan, an image, a PDF the local reader cannot open, a
password-protected or broken PDF): original unchanged, no transcript, the reason in [transkription] modell
("ohne Abschrift: ..."), title from the file name - never a call to the API transcriber. The preview counts
them, the list 'nicht aufgenommen' loses them once archived, a later 'dokumente transkribieren
--api-erlauben' fills the text in. Without --lokal nothing changes. Invented data only."""
import json

from PIL import Image

from documents.intake.intake_case import IntakeCase
from documents.transcription.test_pdf_probe import BAD_MEDIABOX, ENCRYPTED
from finanzanalyse.documents.transcription.no_transcript import NoTranscript

BROKEN = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog"


class LocalWithoutTextTest(IntakeCase):
    def papers(self) -> dict[str, str]:
        """name -> sha256 of the five papers without a local text, below self.outside"""
        Image.new("RGB", (300, 400), "white").save(self.outside / "steuerbescheid_scan.pdf", "PDF")
        Image.new("RGB", (60, 80), "white").save(self.outside / "geburtsurkunde.jpg", "JPEG")
        self.put(self.outside / "unlesbar.pdf", BAD_MEDIABOX)
        self.put(self.outside / "geschuetzt.pdf", ENCRYPTED)
        self.put(self.outside / "kaputt.pdf", BROKEN)
        return {p.name: self.sha(p) for p in self.outside.iterdir()}

    def test_lokal_stores_files_without_text_never_calls_the_api_and_finds_them_again(self):
        papers = self.papers()
        out, _ = self.run_fails("dokumente", "intake", str(self.outside))         # without --lokal: as before
        self.assertIn("geschuetzt.pdf: PDF ist mit einem Passwort geschützt", out)
        self.assertEqual(set(dict(self.rows("SELECT name, reason FROM document_not_filed"))),
                         {"geschuetzt.pdf", "kaputt.pdf"})
        self.assertEqual(len(self.indexed()), 3, "scan, image and unreadable PDF went the API way")
        api_before = list(self.api_names())
        data = json.loads(self.finanz("dokumente", "intake", str(self.outside), "--lokal", "--dry-run", "--json")[1])
        self.assertEqual(sorted(p.replace("\\", "/").rsplit("/", 1)[-1] for p in data["ohne_abschrift"]),
                         ["geschuetzt.pdf", "kaputt.pdf"], "the other three are archived already")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--lokal")
        self.assertEqual(self.api_names(), api_before, "no call for a lokal run")
        self.assertEqual(dict(self.rows("SELECT name, reason FROM document_not_filed")), {},
                         "archived: off the list 'nicht aufgenommen'")
        for name, why in (("geschuetzt.pdf", NoTranscript.PASSWORD), ("kaputt.pdf", NoTranscript.BROKEN)):
            doc = self.store.find(papers[name])
            self.assertEqual(doc.original_path.read_bytes(), (self.outside / name).read_bytes(), "unchanged")
            header = doc.header
            self.assertEqual((header.transkription.quelle, header.transkription.modell, header.nur_lokal),
                             ("lokal", NoTranscript.marker(why), True))
            self.assertEqual(header.titel, name.rsplit(".", 1)[0])
            self.assertEqual(doc.text.strip(), "")
            self.assertEqual(len(header.herkunft), 1)

    def test_preview_counts_them_and_a_lokal_run_stores_all_five_without_a_call(self):
        papers = self.papers()
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--lokal", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("nur lokal ohne Abschrift abgelegt", out)
        self.assertIn("5 Datei(en)", next(line for line in out.splitlines() if "ohne Abschrift" in line))
        self.run_ok("dokumente", "intake", str(self.outside), "--lokal")
        self.assertEqual(self.api_names(), [])
        self.assertEqual([local for _, local in self.create_calls], [True])
        models = dict(self.rows("SELECT original_name, transcription_model FROM document"))
        self.assertEqual(models, {"steuerbescheid_scan.pdf": NoTranscript.marker(NoTranscript.SCAN),
                                  "geburtsurkunde.jpg": NoTranscript.marker(NoTranscript.IMAGE),
                                  "unlesbar.pdf": NoTranscript.marker(NoTranscript.UNREADABLE),
                                  "geschuetzt.pdf": NoTranscript.marker(NoTranscript.PASSWORD),
                                  "kaputt.pdf": NoTranscript.marker(NoTranscript.BROKEN)})
        self.assertEqual(sorted(self.indexed()), sorted(papers.values()))
        found = json.loads(self.run_ok("dokumente", "suche", "geburtsurkunde", "--json"))
        self.assertIn(papers["geburtsurkunde.jpg"], json.dumps(found), "found by its name")
        out = self.run_ok("dokumente", "transkribieren", papers["steuerbescheid_scan.pdf"][:8], "--api-erlauben")
        self.assertEqual(len(self.api.requests), 1, "released later: the text is filled in")
        header = self.store.find(papers["steuerbescheid_scan.pdf"]).header
        self.assertEqual(header.transkription.quelle, "api")
        self.assertFalse(NoTranscript.is_marker(header.transkription.modell))
