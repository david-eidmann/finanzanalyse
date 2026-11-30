"""The old Word reader against documents written by the test's own writer (invented data): pieces in
both encodings, a field (result kept, code dropped), a table, footnotes; refusals for Word 6,
encryption and an unclosed field."""
import tempfile
import unittest
from pathlib import Path

from finanzanalyse.documents.localtext.local_text_readers import LocalTextReaders
from finanzanalyse.documents.transcription.errors import (
    PasswordProtectedDocumentError, UnreadableDocumentError)

from .doc_file_builder import DocFileBuilder
from .ole_file_builder import OleFileBuilder


class DocReaderTest(unittest.TestCase):
    MAIN = ["Musterfirma GmbH\rRechnung 4711 vom ",
            "\x13 DATE \\@ \"dd.MM.yyyy\" \x1401.02.2027\x15\r",
            "Betrag 123,45 € für Größe M\x02\r",
            "Pos\x07Menge\x07\x07Schraube\x077\x07\x07\x0cSeite zwei → Lager\x01\r",
            "Buchungstag\x07Betrag\x07\x0701.02.2027\x07-12,50\x07\x07Ende\r"]
    FOOTNOTE = "\x02 Zahlbar ohne Abzug.\r"

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)

    def _read(self, **options):
        main_chars = sum(len(piece) for piece in self.MAIN)
        streams = DocFileBuilder.streams(self.MAIN + [self.FOOTNOTE, "\r"], main_chars, len(self.FOOTNOTE), **options)
        path = Path(self._dir.name) / "brief.doc"
        path.write_bytes(OleFileBuilder.build(streams))
        return LocalTextReaders.read(path)

    def test_text_complete_and_correct(self):
        extracted = self._read()
        self.assertEqual(extracted.text,
                         "Musterfirma GmbH\nRechnung 4711 vom 01.02.2027\nBetrag 123,45 € für Größe M\n"
                         "\n| Pos | Menge |\n| --- | --- |\n| Schraube | 7 |\n\nSeite zwei → Lager\n\n"
                         "| Buchungstag | Betrag |\n| --- | --- |\n| 01.02.2027 | -12,50 |\n\nEnde\n\n"
                         "Fußnoten:\n\nZahlbar ohne Abzug.\n")
        self.assertIsNone(extracted.parts)
        self.assertEqual(extracted.table_heads, ((("Pos", "Menge"), ("Schraube", "7")),
                                                 (("Buchungstag", "Betrag"), ("01.02.2027", "-12,50"))))

    def test_text_boxes_and_endnotes_are_read_comments_named(self):
        """text boxes are stories of their own behind the comments and endnotes (MS-DOC FibRgLw97)"""
        main = "Musterfirma GmbH\rRechnung\r"
        comment = "\x05 Bitte prüfen.\r"
        endnote = "\x02 Quelle: Preisliste 2027.\r"
        boxes = "Rechnungsnummer RE-0815\rDatum 01.02.2027\r\r"
        header_boxes = "Musterweg 1\r12345 Musterstadt\r\r"
        stories = {7: len(comment), 8: len(endnote), 9: len(boxes), 10: len(header_boxes)}
        streams = DocFileBuilder.streams([main, comment, endnote, boxes, header_boxes, "\r"], len(main),
                                         stories=stories)
        path = Path(self._dir.name) / "kasten.doc"
        path.write_bytes(OleFileBuilder.build(streams))
        extracted = LocalTextReaders.read(path)
        self.assertEqual(extracted.text,
                         "Musterfirma GmbH\nRechnung\n\nEndnoten:\n\nQuelle: Preisliste 2027.\n\n"
                         "Textfelder:\n\nRechnungsnummer RE-0815\nDatum 01.02.2027\n\n"
                         "Textfelder in Kopf- und Fußzeilen:\n\nMusterweg 1\n12345 Musterstadt\n")
        self.assertNotIn("Bitte prüfen", extracted.text)
        self.assertEqual(extracted.notes, ("Kommentare (Anmerkungen am Rand) wurden nicht abgeschrieben.",))

    def test_word6_encrypted_and_broken_are_refused(self):
        with self.assertRaises(PasswordProtectedDocumentError):
            self._read(encrypted=True)
        with self.assertRaises(UnreadableDocumentError) as caught:
            self._read(version=104)
        self.assertIn("in Word als .docx speichern", str(caught.exception))
        self.MAIN = self.MAIN[:1] + ["\x13 PAGE \r"]
        with self.assertRaises(UnreadableDocumentError):
            self._read()


if __name__ == "__main__":
    unittest.main()
