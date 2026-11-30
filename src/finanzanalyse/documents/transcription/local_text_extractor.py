"""The text layer of a file, read locally (no network): PDF via pdfplumber, page by page with the
same page markers the API transcript uses (PageMarkers); .txt decoded by the one rule of the local
readers (TextDecoding: UTF-16 with BOM, UTF-8, else Windows-1252); images have no text layer (None, 1 page); an EXTRACTED type (docx, xlsx, ...) through
its local reader (LocalTextReaders - text only, no pages; DocumentReader keeps the reader's notes).

A PDF the parser cannot read - whatever pdfplumber/pdfminer raise on a damaged file, which is more
than their own exception classes - is an UnreadableDocumentError naming the exception type and
message (traceback in the log) and carrying pdfminer's own exception class in reader_error (an
encrypted file: 'PDFPasswordIncorrect'). DocumentReader then takes a second look (PdfProbe). An
error of close() on such a file never replaces that result (_close).

Not banking's PdfTextExtractor: that one returns positioned words tuned for statement columns,
drops rotated text and raises BankFileError; a document wants pdfplumber's reading-order text."""
from __future__ import annotations

import logging
from pathlib import Path

from ..localtext.local_text_readers import LocalTextReaders
from ..localtext.text_decoding import TextDecoding
from .document_media_type import DocumentMediaType
from .errors import UnreadableDocumentError, UnsupportedDocumentError
from .page_markers import PageMarkers

log = logging.getLogger("finanzanalyse.documents.transcription")


class LocalTextExtractor:
    EMPTY_PAGE = "[kein Text auf dieser Seite]"     # stands for a page without text (TextFingerprint drops it)

    def extract(self, path: Path) -> tuple[str | None, int | None]:
        """(text or None when there is no text layer, pages or None when unknown)"""
        path = Path(path)
        media_type = DocumentMediaType.of(path)
        if media_type == DocumentMediaType.PDF:
            return self._pdf(path)
        if media_type == DocumentMediaType.TEXT:
            return self._text(path), None
        if DocumentMediaType.is_extracted(media_type):     # the text only; the notes: DocumentReader
            return LocalTextReaders.read(path).text, None
        if DocumentMediaType.is_image(media_type):
            return None, 1
        raise UnsupportedDocumentError(f"{path.name}: Medientyp {media_type!r} hat keinen lokalen Leser")

    def page_count(self, path: Path) -> int:
        pdf = self._open_pdf(path)
        try:
            return len(pdf.pages)
        finally:
            self._close(pdf, path)

    def _pdf(self, path: Path) -> tuple[str | None, int]:
        pdf = self._open_pdf(path)
        try:
            pages = [(page.extract_text() or "").strip() for page in pdf.pages]
        except Exception as e:      # noqa: BLE001 - a damaged PDF raises nearly anything
            raise self._unreadable(path, e) from None
        finally:
            self._close(pdf, path)
        log.debug("%s: %d pages, %d with text", path.name, len(pages), sum(1 for p in pages if p))
        if not any(pages):
            return None, len(pages)
        parts = []
        for number, text in enumerate(pages, start=1):
            parts.append(PageMarkers.marker(number))
            parts.append(text or self.EMPTY_PAGE)
        return "\n\n".join(parts) + "\n", len(pages)

    @classmethod
    def _open_pdf(cls, path: Path):
        import pdfplumber  # heavy, loaded only when a PDF is read

        pdf = None
        try:
            pdf = pdfplumber.open(path)
            len(pdf.pages)  # parses the page tree: a broken or encrypted file fails here, not later
            return pdf
        except OSError:
            cls._close(pdf, path)
            raise
        except Exception as e:      # noqa: BLE001 - a damaged PDF raises nearly anything
            cls._close(pdf, path)
            raise cls._unreadable(path, e) from None

    @staticmethod
    def _close(pdf, path: Path) -> None:
        """close the parser; on a damaged file close() itself can raise - the text (or the reason it
        could not be read) is already known then, so that error must not replace it. pdfplumber's
        close() closes the pages first and the file last: when a broken page raises there, the file
        itself is closed here - an open handle locks the file on Windows (no move, no delete)"""
        if pdf is None:
            return
        try:
            pdf.close()
        except Exception as e:      # noqa: BLE001 - a damaged PDF raises nearly anything, also here
            log.debug("%s: closing the PDF failed (%s: %s)", Path(path).name, type(e).__name__, e)
            stream = getattr(pdf, "stream", None)
            if stream is not None and not getattr(pdf, "stream_is_external", True):
                stream.close()

    @classmethod
    def _unreadable(cls, path: Path, error: Exception) -> UnreadableDocumentError:
        log.warning("%s: PDF not readable", Path(path).name, exc_info=error)
        detail = str(error).strip()
        return UnreadableDocumentError(f"{Path(path).name}: PDF lässt sich nicht lesen ({type(error).__name__}"
                                       + (f": {detail[:200]}" if detail else "") + ")",
                                       reader_error=cls._reader_error(error))

    @staticmethod
    def _reader_error(error: BaseException) -> str:
        """the class name of pdfminer's own exception: pdfplumber wraps it as the first argument of a
        PdfminerException (an encrypted file: PdfminerException(PDFPasswordIncorrect()))"""
        seen = set()
        while id(error) not in seen:
            seen.add(id(error))
            inner = error.args[0] if error.args and isinstance(error.args[0], BaseException) else error.__cause__
            if inner is None:
                break
            error = inner
        return type(error).__name__

    @staticmethod
    def _text(path: Path) -> str | None:
        text = TextDecoding.decode(path.read_bytes()).strip()
        return text + "\n" if text else None
