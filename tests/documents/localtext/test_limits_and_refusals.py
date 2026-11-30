"""The dangerous cases: oversized parts and files, passwords, broken containers, the cut, the markers."""
from unittest import mock

from finanzanalyse.documents.localtext.docx_reader import DocxReader
from finanzanalyse.documents.localtext.extracted_text_builder import ExtractedTextBuilder
from finanzanalyse.documents.localtext.local_text_limits import LocalTextLimits
from finanzanalyse.documents.localtext.local_text_readers import LocalTextReaders
from finanzanalyse.documents.localtext.part_markers import PartMarkers
from finanzanalyse.documents.localtext.xlsx_reader import XlsxReader
from finanzanalyse.documents.transcription.errors import (DocumentTooLargeError, PasswordProtectedDocumentError,
                                                          UnreadableDocumentError)
from finanzanalyse.documents.transcription.page_markers import PageMarkers
from support.scratch_dirs import TempDirTestCase

from .office_package_builder import OfficePackageBuilder as B

BODY = '<w:p><w:r><w:t>Hallo</w:t></w:r></w:p>'


class RefusalsTest(TempDirTestCase):
    def test_part_over_the_byte_limit_is_refused(self):
        path = B.docx(self.tmp / "a.docx", BODY)
        with mock.patch.object(LocalTextLimits, "MAX_PART_BYTES", 50):
            with self.assertRaises(DocumentTooLargeError) as caught:
                DocxReader().read(path)
        self.assertTrue(str(caught.exception).startswith("a.docx:"))

    def test_file_over_the_limit_is_not_opened(self):
        path = B.docx(self.tmp / "a.docx", BODY)
        with mock.patch.object(LocalTextLimits, "MAX_FILE_BYTES", 100):
            with self.assertRaises(DocumentTooLargeError):
                LocalTextReaders.read(path)
        self.assertIn("Hallo", LocalTextReaders.read(path).text)

    def test_encrypted_member_and_ole_container_are_password_protected(self):
        path = B.docx(self.tmp / "a.docx", BODY)
        data = bytearray(path.read_bytes())
        for signature in (b"PK\x03\x04", b"PK\x01\x02"):   # set bit 0 of the general purpose flag everywhere
            offset = data.find(signature)
            while offset >= 0:
                data[offset + (6 if signature == b"PK\x03\x04" else 8)] |= 1
                offset = data.find(signature, offset + 4)
        flagged = self.tmp / "b.docx"
        flagged.write_bytes(bytes(data))
        with self.assertRaises(PasswordProtectedDocumentError):
            DocxReader().read(flagged)
        ole = self.tmp / "c.xlsx"
        ole.write_bytes(bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 600)
        with self.assertRaises(PasswordProtectedDocumentError) as caught:
            XlsxReader().read(ole)
        self.assertIn("c.xlsx", str(caught.exception))

    def test_broken_zip_and_wrong_content_are_unreadable(self):
        broken = self.tmp / "x.docx"
        broken.write_bytes(b"das ist kein zip")
        with self.assertRaises(UnreadableDocumentError) as caught:
            DocxReader().read(broken)
        self.assertNotIsInstance(caught.exception, PasswordProtectedDocumentError)
        empty = B.docx(self.tmp / "leer.docx", "")
        with self.assertRaises(UnreadableDocumentError):
            DocxReader().read(empty)


class CutAndMarkersTest(TempDirTestCase):
    def test_cut_note_and_complete_text_otherwise(self):
        builder = ExtractedTextBuilder("lang.csv")
        builder.text("\n".join(f"Zeile {i}" for i in range(100)))
        with mock.patch.object(LocalTextLimits, "MAX_TEXT_CHARS", 200):
            result = builder.build()
        self.assertTrue(result.cut)
        self.assertTrue(result.text.endswith("\n"))
        self.assertEqual(result.total_chars, len("\n".join(f"Zeile {i}" for i in range(100))) + 1)
        self.assertIn("Abschrift gekürzt: die ersten", result.notes[0])
        self.assertIn("das Original ist vollständig abgelegt", result.notes[0])

    def test_part_markers_never_look_like_page_markers(self):
        for marker in (PartMarkers.sheet(3, "Seite 2 -- Umsatz\nSeite 4"), PartMarkers.sheet(1), PartMarkers.slide(2)):
            self.assertIsNone(PageMarkers.PATTERN.search(marker), marker)
            self.assertNotIn("--", marker[4:-3])
