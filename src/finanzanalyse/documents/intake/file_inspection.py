"""What the intake knows about a file before any transcription: type, size, pages and the local
text layer. of() raises the named TranscriptionErrors (unsupported type, unreadable, too large for
the API - the last only for a file that would go to the API), so a file is refused before a call
is paid for and --dry-run can name the reason."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..transcription.document_limits import DocumentLimits
from ..transcription.document_media_type import DocumentMediaType
from ..transcription.local_text_extractor import LocalTextExtractor


@dataclass(frozen=True)
class FileInspection:
    media_type: str
    size_bytes: int
    pages: int | None
    local_text: str | None

    @classmethod
    def of(cls, path: Path, api: bool, extractor: LocalTextExtractor | None = None) -> "FileInspection":
        path = Path(path)
        media_type = DocumentMediaType.of(path)
        text, pages = (extractor or LocalTextExtractor()).extract(path)
        if api:
            DocumentLimits.check(path, media_type, pages)
        return cls(media_type, path.stat().st_size, pages, text)

    @property
    def pages_without_text(self) -> int:
        """pages without a text layer (a scan, a photo, an image page in a PDF): what the local checks
        (bank statement, same text) cannot read. A .txt has none; an image is one such page."""
        if self.media_type == DocumentMediaType.TEXT:
            return 0
        if self.local_text is None:
            return max(1, self.pages or 1)
        return self.local_text.count(LocalTextExtractor.EMPTY_PAGE)

    @property
    def kind(self) -> str:
        """short type for the output ('pdf', 'jpg', ...)"""
        return {DocumentMediaType.PDF: "pdf", DocumentMediaType.JPEG: "jpg", DocumentMediaType.PNG: "png",
                DocumentMediaType.TEXT: "txt"}.get(self.media_type, self.media_type)
