"""A PDF the local reader cannot open: never sent when it is password-protected or broken, sent (with
PDFium's page count, or with the page count unknown) when only pdfminer stumbles. Invented minimal
PDFs built here; what pdfplumber and pypdfium2 do with them was checked against the installed
versions (pdfplumber 0.11.11, pypdfium2 5.15.2)."""
import warnings

from finanzanalyse.documents.transcription.document_reader import DocumentReader
from finanzanalyse.documents.transcription.errors import BrokenDocumentError, PasswordProtectedDocumentError
from finanzanalyse.documents.transcription.local_reading import LocalReading
from finanzanalyse.documents.transcription.pdf_probe import PdfProbe
from support.scratch_dirs import TempDirTestCase

CATALOG = b"<< /Type /Catalog /Pages 2 0 R >>"
PAGES = b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"
PAGE = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"
FILE_ID = b"/ID [<00112233445566778899aabbccddeeff> <00112233445566778899aabbccddeeff>] "


def pdf_bytes(objects: list[bytes], trailer_extra: bytes = b"") -> bytes:
    """a minimal PDF with a correct cross-reference table"""
    body, offsets = b"%PDF-1.4\n", []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    xref = len(body)
    body += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    body += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return body + (b"trailer\n<< /Size %d /Root 1 0 R " % (len(objects) + 1) + trailer_extra
                   + b">>\nstartxref\n%d\n%%%%EOF\n" % xref)


ENCRYPTED = pdf_bytes([CATALOG, PAGES, PAGE, b"<< /Filter /Standard /V 1 /R 2 /O <" + b"41" * 32 + b"> /U <"
                       + b"42" * 32 + b"> /P -4 >>"], b"/Encrypt 4 0 R " + FILE_ID)
BAD_MEDIABOX = pdf_bytes([CATALOG, PAGES, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0] >>"])  # pdfminer fails
PAGES_WITHOUT_TYPE = pdf_bytes([CATALOG, b"<< /Kids [3 0 R] /Count 1 >>", b"<< /Parent 2 0 R /MediaBox [0 0 200 200] >>"])


class PdfProbeTest(TempDirTestCase):
    def file(self, name: str, data: bytes):
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def read(self, data: bytes, probe: PdfProbe | None = None) -> LocalReading:
        path = self.file("Vorlage.pdf", data)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return DocumentReader(probe=probe).read(path)
        finally:
            path.unlink()       # no reader keeps the file open (Windows would lock it for the intake)

    def test_password_protected_is_never_sent(self):
        for probe in (PdfProbe(), PdfProbe(use_pdfium=False)):
            with self.subTest(pdfium=probe.use_pdfium), self.assertRaises(PasswordProtectedDocumentError) as cm:
                self.read(ENCRYPTED, probe)
            self.assertIn("Passwort", str(cm.exception))

    def test_no_pdf_or_truncated_is_broken(self):
        for data in (b"Dies ist kein PDF, nur Text.\n", b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog"):
            with self.subTest(data=data[:12]), self.assertRaises(BrokenDocumentError):
                self.read(data)

    def test_unreadable_locally_but_sendable_with_pdfiums_page_count(self):
        self.assertEqual(self.read(BAD_MEDIABOX), LocalReading(None, 1, locally_unreadable=True))
        self.assertEqual(self.read(PAGES_WITHOUT_TYPE), LocalReading(None, 1, locally_unreadable=True))

    def test_without_a_second_reader_the_page_count_is_unknown(self):
        self.assertEqual(self.read(BAD_MEDIABOX, PdfProbe(use_pdfium=False)),
                         LocalReading(None, None, locally_unreadable=True))

    def test_a_readable_pdf_stays_as_today(self):
        reading = self.read(pdf_bytes([CATALOG, PAGES, PAGE]))
        self.assertEqual((reading.pages, reading.locally_unreadable), (1, False))
