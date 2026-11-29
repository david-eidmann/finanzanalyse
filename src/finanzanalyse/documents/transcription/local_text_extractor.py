"""The text layer of a file, read locally (no network): PDF via pdfplumber, page by page with the
same page markers the API transcript uses ('<!-- Seite N -->'); .txt decoded (UTF-8, else
Windows-1252); images have no text layer (None, 1 page).

Not banking's PdfTextExtractor: that one returns positioned words tuned for statement columns,
drops rotated text and raises BankFileError; a document wants pdfplumber's reading-order text."""
from __future__ import annotations

import logging
from pathlib import Path

from .document_media_type import DocumentMediaType
from .errors import UnreadableDocumentError

log = logging.getLogger("finanzanalyse.documents.transcription")


class LocalTextExtractor:
    PAGE_MARKER = "<!-- Seite {} -->"

    def extract(self, path: Path) -> tuple[str | None, int | None]:
        """(text or None when there is no text layer, pages or None when unknown)"""
        path = Path(path)
        media_type = DocumentMediaType.of(path)
        if media_type == DocumentMediaType.PDF:
            return self._pdf(path)
        if media_type == DocumentMediaType.TEXT:
            return self._text(path), None
        return None, 1

    def page_count(self, path: Path) -> int:
        with self._open_pdf(path) as pdf:
            return len(pdf.pages)

    def _pdf(self, path: Path) -> tuple[str | None, int]:
        from pdfplumber.utils.exceptions import PdfminerException

        with self._open_pdf(path) as pdf:
            try:
                pages = [(page.extract_text() or "").strip() for page in pdf.pages]
            except PdfminerException as e:
                raise UnreadableDocumentError(f"{path.name}: PDF lässt sich nicht lesen "
                                              f"({type(e).__name__})") from None
        log.debug("%s: %d pages, %d with text", path.name, len(pages), sum(1 for p in pages if p))
        if not any(pages):
            return None, len(pages)
        parts = []
        for number, text in enumerate(pages, start=1):
            parts.append(self.PAGE_MARKER.format(number))
            parts.append(text or "[kein Text auf dieser Seite]")
        return "\n\n".join(parts) + "\n", len(pages)

    @staticmethod
    def _open_pdf(path: Path):
        import pdfplumber  # heavy, loaded only when a PDF is read
        from pdfminer.pdfparser import PDFSyntaxError
        from pdfplumber.utils.exceptions import PdfminerException

        pdf = None
        try:
            pdf = pdfplumber.open(path)
            len(pdf.pages)  # parses the page tree: a broken or encrypted file fails here, not later
            return pdf
        except (PDFSyntaxError, PdfminerException) as e:
            if pdf is not None:
                pdf.close()
            raise UnreadableDocumentError(f"{Path(path).name}: PDF lässt sich nicht lesen "
                                          f"({type(e).__name__})") from None

    @staticmethod
    def _text(path: Path) -> str | None:
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        text = text.replace("\r\n", "\n").strip()
        return text + "\n" if text else None
