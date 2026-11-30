"""Second look at a PDF the local text reader (pdfplumber/pdfminer) could not open: is it
password-protected, no PDF at all / truly broken, or a file the API may still read?

The API reads PDFs itself, so a file pdfminer stumbles over (a bad MediaBox, an odd page tree) is
not lost. Order of the checks:
1. no '%PDF-' in the first HEAD_BYTES bytes -> BrokenDocumentError (no PDF at all);
2. with pypdfium2 (a dependency of pdfplumber, Google's PDFium - the reader of Chrome): it opens
   the file -> sendable, its page count is the page count; it says FPDF_ERR_PASSWORD or
   FPDF_ERR_SECURITY -> PasswordProtectedDocumentError; any other load error, or no pages ->
   BrokenDocumentError (two readers failed);
3. without pypdfium2: pdfminer said PDFPasswordIncorrect / PDFEncryptionError, or the file carries
   an /Encrypt entry -> PasswordProtectedDocumentError (fail closed: an encrypted file that pdfminer
   could not open is not sent); else sendable with the page count unknown.

A PDF with an empty user password that pdfminer opens never comes here (it stays as today).
PDFium is not thread-safe: every use holds _LOCK."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from .errors import BrokenDocumentError, PasswordProtectedDocumentError

log = logging.getLogger("finanzanalyse.documents.transcription")

_LOCK = threading.Lock()


class PdfProbe:
    MAGIC = b"%PDF-"
    HEAD_BYTES = 1024                    # the header may follow some junk bytes (PDF 1.7, 7.5.2 tolerance)
    ENCRYPT_KEY = b"/Encrypt"
    ENCRYPTION_ERRORS = ("PDFPasswordIncorrect", "PDFEncryptionError")
    PDFIUM_PASSWORD = 4                  # FPDF_ERR_PASSWORD
    PDFIUM_SECURITY = 5                  # FPDF_ERR_SECURITY (unsupported security handler)

    def __init__(self, use_pdfium: bool = True):
        self.use_pdfium = use_pdfium

    def pages(self, path: Path, reader_error: str = "") -> int | None:
        """the page count of a PDF the API may get (None: unknown); reader_error: the class name of
        pdfminer's exception. Raises PasswordProtectedDocumentError, BrokenDocumentError; OSError
        passes."""
        path = Path(path)
        with path.open("rb") as f:
            head = f.read(self.HEAD_BYTES)
        if self.MAGIC not in head:
            raise BrokenDocumentError(f"{path.name}: keine PDF-Datei (kein PDF-Kopf) - nicht gesendet",
                                      reader_error=reader_error)
        pdfium = self._pdfium()
        if pdfium is not None:
            return self._pdfium_pages(pdfium, path, reader_error)
        if reader_error in self.ENCRYPTION_ERRORS or self.ENCRYPT_KEY in path.read_bytes():
            raise self._password(path, reader_error)
        log.info("%s: not readable locally, no second reader - page count unknown", path.name)
        return None

    def _pdfium(self):
        if not self.use_pdfium:
            return None
        try:
            import pypdfium2  # comes with pdfplumber; loaded only for a file pdfminer cannot open
        except ImportError:
            log.info("pypdfium2 missing - PDF probe without a second reader")
            return None
        return pypdfium2

    def _pdfium_pages(self, pdfium, path: Path, reader_error: str) -> int:
        with _LOCK:
            try:
                document = pdfium.PdfDocument(str(path))
            except pdfium.PdfiumError as e:
                code = getattr(e, "err_code", None)
                if code in (self.PDFIUM_PASSWORD, self.PDFIUM_SECURITY):
                    raise self._password(path, reader_error) from None
                raise BrokenDocumentError(f"{path.name}: PDF ist beschädigt, auch PDFium kann es nicht öffnen "
                                          f"({e}) - nicht gesendet", reader_error=reader_error) from None
            try:
                pages = len(document)
            finally:
                document.close()
        if pages < 1:
            raise BrokenDocumentError(f"{path.name}: PDF ohne Seiten - nicht gesendet", reader_error=reader_error)
        log.info("%s: not readable locally, PDFium reads %d pages - goes to the API without a text layer",
                 path.name, pages)
        return pages

    @staticmethod
    def _password(path: Path, reader_error: str) -> PasswordProtectedDocumentError:
        return PasswordProtectedDocumentError(
            f"{path.name}: PDF ist mit einem Passwort geschützt - nicht gesendet (ohne Passwort speichern "
            "oder ausdrucken und einscannen)", reader_error=reader_error)
