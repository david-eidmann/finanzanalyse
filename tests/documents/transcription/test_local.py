"""LocalTextExtractor and LocalTranscriber: text layer only, no network."""
from datetime import date

from PIL import Image

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from finanzanalyse.documents.transcription.document_media_type import DocumentMediaType
from finanzanalyse.documents.transcription.errors import UnreadableDocumentError, UnsupportedDocumentError
from finanzanalyse.documents.transcription.local_text_extractor import LocalTextExtractor
from finanzanalyse.documents.transcription.local_transcriber import LocalTranscriber
from finanzanalyse.documents.transcription.transcription_hints import TranscriptionHints
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase


class LocalTextExtractorTest(TempDirTestCase):
    def test_pdf_pages_with_markers(self):
        pdf = StatementPdfWriter().write(self.tmp / "brief.pdf", [
            [(50, 50, "Erfundener Verein e.V.")], [(50, 50, "Beitrag 2027")]])
        text, pages = LocalTextExtractor().extract(pdf)
        self.assertEqual(pages, 2)
        self.assertLess(text.index("<!-- Seite 1 -->"), text.index("Erfundener"))
        self.assertLess(text.index("<!-- Seite 2 -->"), text.index("Beitrag 2027"))
        self.assertEqual(LocalTextExtractor().page_count(pdf), 2)

    def test_pdf_without_text_layer(self):
        pdf = StatementPdfWriter().write(self.tmp / "scan.pdf", [[]])
        self.assertEqual(LocalTextExtractor().extract(pdf), (None, 1))

    def test_text_utf8_and_windows_1252(self):
        utf8 = self.tmp / "a.txt"
        utf8.write_bytes("Zählerstand 1234\r\n".encode("utf-8"))
        ansi = self.tmp / "b.txt"
        ansi.write_bytes("Gebühr".encode("cp1252"))
        self.assertEqual(LocalTextExtractor().extract(utf8), ("Zählerstand 1234\n", None))
        self.assertEqual(LocalTextExtractor().extract(ansi), ("Gebühr\n", None))

    def test_image_has_no_text_layer(self):
        jpg = self.tmp / "foto.JPG"
        Image.new("RGB", (10, 10)).save(jpg, format="JPEG")
        self.assertEqual(LocalTextExtractor().extract(jpg), (None, 1))

    def test_unsupported_and_broken(self):
        doc = self.tmp / "brief.rtf"       # .docx is read locally since the file-type table
        doc.write_bytes(b"x")
        with self.assertRaises(UnsupportedDocumentError) as cm:
            LocalTextExtractor().extract(doc)
        self.assertIn("brief.rtf", str(cm.exception))
        bad = self.tmp / "kaputt.pdf"
        bad.write_bytes(b"kein pdf")
        with self.assertRaises(UnreadableDocumentError):
            LocalTextExtractor().extract(bad)


class LocalTranscriberTest(TempDirTestCase):
    def test_text_layer_plus_hints_nothing_guessed(self):
        pdf = StatementPdfWriter().write(self.tmp / "2026-11-14_rechnung.pdf", [[(50, 50, "Rechnung 99")]])
        hints = TranscriptionHints(date=date(2026, 11, 14), title="Rechnung", sender="Beispiel GmbH", tags=("haus",))
        r = LocalTranscriber().transcribe(TranscriptionRequest(pdf, DocumentMediaType.PDF, date(2026, 11, 29),
                                                               hints=hints))
        self.assertIn("Rechnung 99", r.text)
        self.assertEqual((r.datum, r.titel, r.absender, r.tags, r.kurzname),
                         (date(2026, 11, 14), "Rechnung", "Beispiel GmbH", ("haus",), "Beispiel GmbH Rechnung"))
        self.assertEqual((r.betrag_cent, r.frist, r.handlungsbedarf, r.zusammenfassung), (None, None, "", ""))
        self.assertEqual((r.quelle, r.modell, r.prompt_version, r.input_tokens, r.seiten), ("lokal", "", 0, 0, 1))

    def test_given_text_is_used_and_scan_gives_empty_text(self):
        png = self.tmp / "scan.png"
        Image.new("RGB", (10, 10)).save(png)
        r = LocalTranscriber().transcribe(TranscriptionRequest(png, DocumentMediaType.PNG, date(2026, 11, 29)))
        self.assertEqual((r.text, r.kurzname, r.seiten), ("", "scan", 1))
        r = LocalTranscriber().transcribe(TranscriptionRequest(png, DocumentMediaType.PNG, date(2026, 11, 29),
                                                               local_text="schon da\n", pages=1))
        self.assertEqual(r.text, "schon da\n")
