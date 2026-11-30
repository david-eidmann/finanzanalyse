"""The API's input limits, checked locally before a file is sent (claude-api skill / Vision docs,
as of 2026-11): a PDF request at most 32 MB (base64 inflates by 4/3, the prompt needs room too)
and at most 600 pages (1M-context models); an image at most 10 MB base64-encoded and at most
8000 x 8000 px. A text file goes into the prompt as text and shares the request limit. An EXTRACTED
file is never sent (only its locally extracted text, cut to HeaderPrompt.HEADER_TEXT_CHARS): no limit
of the API applies to it."""
from __future__ import annotations

import logging
from pathlib import Path

from .document_media_type import DocumentMediaType
from .errors import DocumentTooLargeError, UnreadableDocumentError

log = logging.getLogger("finanzanalyse.documents.transcription")


class DocumentLimits:
    REQUEST_BYTES = 32_000_000          # whole request, decimal MB to stay on the safe side
    PROMPT_RESERVE_BYTES = 500_000      # system prompt, tag catalogue, schema, hints
    MAX_PDF_PAGES = 600
    IMAGE_BASE64_BYTES = 10_000_000
    MAX_IMAGE_PIXELS = 8000             # per edge

    @classmethod
    def max_file_bytes(cls, media_type: str) -> int:
        if DocumentMediaType.is_extracted(media_type):
            raise ValueError("an EXTRACTED file is never sent - no byte limit of the API applies")
        if DocumentMediaType.is_image(media_type):
            return cls.IMAGE_BASE64_BYTES * 3 // 4
        return (cls.REQUEST_BYTES - cls.PROMPT_RESERVE_BYTES) * 3 // 4

    @classmethod
    def check(cls, path: Path, media_type: str, pages: int | None) -> None:
        """raises DocumentTooLargeError (or UnreadableDocumentError for an image that cannot be
        opened); pages: the PDF's page count. An EXTRACTED file passes: its bytes are never sent"""
        if DocumentMediaType.is_extracted(media_type):
            return
        path = Path(path)
        size = path.stat().st_size
        limit = cls.max_file_bytes(media_type)
        if size > limit:
            raise DocumentTooLargeError(
                f"{path.name}: {size / 1_000_000:.1f} MB - für die API sind höchstens "
                f"{limit / 1_000_000:.1f} MB möglich (Datei verkleinern oder mit --lokal ablegen)")
        if media_type == DocumentMediaType.PDF and pages is not None and pages > cls.MAX_PDF_PAGES:
            raise DocumentTooLargeError(
                f"{path.name}: {pages} Seiten - die API nimmt höchstens {cls.MAX_PDF_PAGES} Seiten "
                "(PDF teilen oder mit --lokal ablegen)")
        if DocumentMediaType.is_image(media_type):
            width, height = cls._image_size(path)
            if max(width, height) > cls.MAX_IMAGE_PIXELS:
                raise DocumentTooLargeError(
                    f"{path.name}: {width} x {height} Pixel - die API nimmt höchstens "
                    f"{cls.MAX_IMAGE_PIXELS} Pixel je Kante (Bild verkleinern)")

    @staticmethod
    def _image_size(path: Path) -> tuple[int, int]:
        from PIL import Image, UnidentifiedImageError  # Pillow comes with pdfplumber; loaded lazily

        try:
            with Image.open(path) as image:
                return image.size
        except (UnidentifiedImageError, OSError) as e:
            raise UnreadableDocumentError(f"{path.name}: Bild lässt sich nicht lesen ({type(e).__name__})") from None
