"""The one entry point for reading a file locally before it is transcribed: LocalTextExtractor
for everything it can read, and for a PDF it cannot open (or in which it finds no page) a second
look by PdfProbe.

read(path) -> LocalReading(text, pages, locally_unreadable), or raises
- PasswordProtectedDocumentError / BrokenDocumentError (never send the file),
- UnsupportedDocumentError (type), UnreadableDocumentError (an image or text the extractor rejects),
- OSError (file gone, no access).
A locally unreadable PDF comes back as LocalReading(None, pages or None, True): the API gets it, the
page count is PDFium's (None when unknown - TranscriptionRequest.local_unreadable keeps the API
transcriber from opening it again).

A file of an EXTRACTED type (docx, xlsx, csv, ...) is read by its local reader
(LocalTextReaders.read): LocalReading(extracted.text, None, extracted=extracted); the reader's errors
(PasswordProtectedDocumentError, DocumentTooLargeError, NotPaperworkError, UnreadableDocumentError)
pass through unchanged."""
from __future__ import annotations

import logging
from pathlib import Path

from ..localtext.local_text_readers import LocalTextReaders
from .document_media_type import DocumentMediaType
from .errors import UnreadableDocumentError
from .local_reading import LocalReading
from .local_text_extractor import LocalTextExtractor
from .pdf_probe import PdfProbe

log = logging.getLogger("finanzanalyse.documents.transcription")


class DocumentReader:
    def __init__(self, extractor: LocalTextExtractor | None = None, probe: PdfProbe | None = None):
        self.extractor = extractor or LocalTextExtractor()
        self.probe = probe or PdfProbe()

    def read(self, path: Path) -> LocalReading:
        path = Path(path)
        media_type = DocumentMediaType.of(path)
        if DocumentMediaType.is_extracted(media_type):
            extracted = LocalTextReaders.read(path)
            return LocalReading(extracted.text, None, extracted=extracted)
        if media_type != DocumentMediaType.PDF:
            text, pages = self.extractor.extract(path)
            return LocalReading(text, pages)
        try:
            text, pages = self.extractor.extract(path)
        except UnreadableDocumentError as e:
            log.info("%s: local reader failed (%s) - second look", path.name, e.reader_error or "?")
            return LocalReading(None, self.probe.pages(path, e.reader_error), locally_unreadable=True)
        if not pages:       # pdfminer found no page: a page tree it does not understand
            log.info("%s: local reader finds no page - second look", path.name)
            return LocalReading(None, self.probe.pages(path), locally_unreadable=True)
        return LocalReading(text, pages)
