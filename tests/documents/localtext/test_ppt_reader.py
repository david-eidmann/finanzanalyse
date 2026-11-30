"""The old PowerPoint reader against presentations written by the test's own writer (invented data):
slide order, placeholder and free texts in both encodings, an empty slide; refusals for encryption and
a presentation without text."""
import tempfile
import unittest
from pathlib import Path

from finanzanalyse.documents.localtext.local_text_readers import LocalTextReaders
from finanzanalyse.documents.transcription.errors import (
    PasswordProtectedDocumentError, UnreadableDocumentError)

from .ole_file_builder import OleFileBuilder
from .ppt_file_builder import PptFileBuilder


class PptReaderTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)

    def _read(self, slides, **options):
        path = Path(self._dir.name) / "vortrag.ppt"
        path.write_bytes(OleFileBuilder.build(PptFileBuilder.streams(slides, **options)))
        return LocalTextReaders.read(path)

    def test_text_complete_and_correct(self):
        extracted = self._read([
            (["Angebot 4711", "Musterfirma GmbH\rZeile zwei\x0bUmbruch"], ["Preis 123,45 € → netto"]),
            ([], []),
            (["Größe".encode("latin-1")], []),
        ])
        self.assertEqual(extracted.text,
                         "<!-- Folie 1 -->\n\nAngebot 4711\n\nMusterfirma GmbH\nZeile zwei\nUmbruch\n\n"
                         "Preis 123,45 € → netto\n\n<!-- Folie 2 -->\n\n[kein Text auf dieser Folie]\n\n"
                         "<!-- Folie 3 -->\n\nGröße\n")
        self.assertEqual(extracted.parts, 3)

    def test_speaker_notes_are_read_and_no_note_without_them(self):
        extracted = self._read([(["Angebot 4711"], [], ["Nur intern: Rabatt nennen"]), (["Ausblick"], [])])
        self.assertEqual(extracted.text,
                         "<!-- Folie 1 -->\n\nAngebot 4711\n\nNotizen:\nNur intern: Rabatt nennen\n\n"
                         "<!-- Folie 2 -->\n\nAusblick\n")
        self.assertEqual(extracted.notes, ())
        only_notes = self._read([([], [], ["Sprechertext"])])
        self.assertEqual(only_notes.text, "<!-- Folie 1 -->\n\nNotizen:\nSprechertext\n")

    def test_encrypted_and_textless_are_refused(self):
        with self.assertRaises(PasswordProtectedDocumentError):
            self._read([(["geheim"], [])], encrypted=True)
        with self.assertRaises(UnreadableDocumentError) as caught:
            self._read([([], []), ([], [])])
        self.assertIn("keinen lesbaren Text", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
